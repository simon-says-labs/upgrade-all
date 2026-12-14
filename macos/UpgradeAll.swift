// Upgrade All.app: the program the LaunchAgent starts, and the password helper for `sudo -A`.
//
// Why an app at all: macOS remembers permissions (files on an external disk, the local network, controlling
// another app) per *responsible program*. Started directly, that is /usr/bin/python3 or the topgrade of the
// day, whose path contains its version, so every update asked again. Started from this app, the app is the
// responsible program for everything below it (python, topgrade, brew, the hooks), and a permission given
// once stays as long as the app keeps its signature.
//
// The app never replaces itself with python (`exec`): after an exec the responsible process would carry
// python's identity again. It starts python as a child, forwards SIGTERM and returns python's exit code.
//
// Modes (first argument):
//   run | step | grant-access | status   start `/usr/bin/python3 -m upgrade_all <arguments>` as a child
//   store-password                    read the password from stdin, keep it in the login keychain
//   forget-password                   remove it from the keychain
//   anything else                     sudo's askpass call (the argument is sudo's prompt): print the password
//
// The keychain item is created by this program, so only this program reads it without a question. In the
// background a question could not be answered: the lookup is made with authentication UI switched off and
// fails instead. A second askpass call for the same sudo within two minutes means the password was wrong:
// the helper refuses, so sudo gives up after one attempt instead of three.
//
// Copyright (c) 2026 Simon Eckmiller. MIT License.

import Foundation
import Security

let service = "labs.simon-says.upgrade-all"
let account = NSUserName()
let python = "/usr/bin/python3"

func fail(_ message: String, _ code: Int32 = 1) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(code)
}

func baseQuery() -> [String: Any] {
    return [kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account]
}

func storePassword() -> Int32 {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    var text = String(decoding: data, as: UTF8.self)
    while text.hasSuffix("\n") || text.hasSuffix("\r") { text.removeLast() }
    if text.isEmpty { fail("store-password: no password on stdin") }
    SecItemDelete(baseQuery() as CFDictionary)
    var item = baseQuery()
    item[kSecValueData as String] = Data(text.utf8)
    item[kSecAttrLabel as String] = "Upgrade All (sudo for unattended updates)"
    let status = SecItemAdd(item as CFDictionary, nil)
    if status != errSecSuccess { fail("store-password: keychain error \(status)") }
    return 0
}

func forgetPassword() -> Int32 {
    let status = SecItemDelete(baseQuery() as CFDictionary)
    return (status == errSecSuccess || status == errSecItemNotFound) ? 0 : 1
}

/// One answer per sudo: sudo asks again only when the password was wrong.
func secondCallForSameSudo() -> Bool {
    let support = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/upgrade-all", isDirectory: true)
    let marker = support.appendingPathComponent("askpass.last")
    let now = Date().timeIntervalSince1970
    let me = "\(getppid())"
    defer {
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        try? "\(me) \(now)".write(to: marker, atomically: true, encoding: .utf8)
    }
    guard let last = try? String(contentsOf: marker, encoding: .utf8) else { return false }
    let parts = last.split(separator: " ")
    guard parts.count == 2, let then = Double(parts[1]) else { return false }
    return String(parts[0]) == me && now - then < 120
}

func askpass() -> Int32 {
    if secondCallForSameSudo() { fail("Upgrade All: the stored password was not accepted; run: upgrade-all password") }
    var query = baseQuery()
    query[kSecReturnData as String] = true
    query[kSecMatchLimit as String] = kSecMatchLimitOne
    // The login keychain is a file keychain: there kSecUseAuthenticationUIFail is what keeps the access
    // question away (LAContext.interactionNotAllowed, its replacement, covers the data protection keychain).
    query[kSecUseAuthenticationUI as String] = kSecUseAuthenticationUIFail
    var result: AnyObject?
    let status = SecItemCopyMatching(query as CFDictionary, &result)
    guard status == errSecSuccess, let data = result as? Data else {
        fail("Upgrade All: no stored password readable without a question (keychain status \(status)); run: upgrade-all password")
    }
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write("\n".data(using: .utf8)!)
    return 0
}

var child: Process?

func runPython(_ arguments: [String]) -> Int32 {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: python)
    process.arguments = ["-m", "upgrade_all"] + arguments
    var env = ProcessInfo.processInfo.environment
    env["UPGRADE_ALL_APP"] = Bundle.main.executablePath ?? CommandLine.arguments[0]
    process.environment = env
    child = process
    for sig in [SIGTERM, SIGINT, SIGHUP] {
        signal(sig) { received in
            child?.interrupt()
            if received == SIGTERM { child?.terminate() }
        }
    }
    do { try process.run() } catch { fail("Upgrade All: cannot start \(python): \(error)", 127) }
    process.waitUntilExit()
    return process.terminationStatus
}

let args = Array(CommandLine.arguments.dropFirst())
let mode = args.first ?? "run"
switch mode {
case "store-password": exit(storePassword())
case "forget-password": exit(forgetPassword())
case "run", "step", "grant-access", "status", "--version": exit(runPython(args.isEmpty ? ["run"] : args))
default: exit(askpass())
}
