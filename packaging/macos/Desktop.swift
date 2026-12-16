import AppKit
import Darwin

// Finder launches one application instance; reopening it reveals the local page.
final class Desktop: NSObject, NSApplicationDelegate {
    var backend: Process?
    var address: URL?
    var closing = false
    let lines = Pipe()
    var pending = Data()

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let item = NSMenuItem()
        menu.addItem(item)
        let actions = NSMenu()
        actions.addItem(withTitle: "Open ChemPipe", action: #selector(reopen), keyEquivalent: "o").target = self
        actions.addItem(withTitle: "Quit ChemPipe", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = actions
        NSApp.mainMenu = menu
        let child = Process()
        child.executableURL = URL(fileURLWithPath: "/bin/bash")
        child.arguments = [Bundle.main.resourceURL!.appendingPathComponent("start.sh").path]
        child.standardOutput = lines
        lines.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { self.consume(data) }
        }
        child.terminationHandler = { process in
            DispatchQueue.main.async {
                if !self.closing {
                    self.report("The local service stopped (exit \(process.terminationStatus)). Check free space in your home directory and reopen ChemPipe.")
                }
            }
        }
        backend = child
        do { try child.run() } catch { report(error.localizedDescription) }
    }

    func consume(_ data: Data) {
        pending.append(data)
        while let n = pending.firstIndex(of: 10) {
            let line = String(decoding: pending[..<n], as: UTF8.self)
            pending.removeSubrange(...n)
            guard line.hasPrefix("ChemPipe http://127.0.0.1:"),
                  let url = URL(string: String(line.dropFirst(9))),
                  url.host == "127.0.0.1" else { continue }
            address = url
            reopen()
        }
    }

    @objc func reopen() { if let url = address { NSWorkspace.shared.open(url) } }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        reopen()
        return true
    }
    func report(_ message: String) {
        let alert = NSAlert()
        alert.messageText = "ChemPipe could not start"
        alert.informativeText = message
        alert.runModal()
        NSApp.terminate(nil)
    }
    func applicationWillTerminate(_ notification: Notification) {
        closing = true
        if let child = backend, child.isRunning { child.terminate() }
    }
}

let app = NSApplication.shared
let delegate = Desktop()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
