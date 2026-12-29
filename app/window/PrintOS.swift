import AppKit
import CryptoKit
import WebKit

// PrintOS in a window of its own. It starts the server, shows its page, and ends it when you quit.
// Built with an address, it shows the PrintOS of another Mac instead and starts nothing.
@main final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandlerWithReply {
    var window: NSWindow!, web: WKWebView!, home: URL?, title: NSKeyValueObservation?
    let server = Process(), keep = Pipe(), said = Pipe()

    static func main() { let app = NSApplication.shared, it = App(); app.delegate = it; app.setActivationPolicy(.regular); withExtendedLifetime(it) { app.run() } }

    func applicationDidFinishLaunching(_: Notification) {
        let own = WKWebViewConfiguration(); own.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "bambu")
        web = WKWebView(frame: .zero, configuration: own); web.navigationDelegate = self; web.uiDelegate = self
        web.underPageBackgroundColor = NSColor(red: 0.169, green: 0.380, blue: 0.322, alpha: 1)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1320, height: 860), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "PrintOS"; window.appearance = NSAppearance(named: .aqua); window.backgroundColor = web.underPageBackgroundColor
        window.minSize = NSSize(width: 400, height: 520); window.isReleasedWhenClosed = false; window.contentView = web; window.center(); window.setFrameAutosaveName("main")
        title = web.observe(\.title) { [weak self] web, _ in self?.window.title = web.title.flatMap { $0.isEmpty ? nil : $0 } ?? "PrintOS" } // it says when Claude asks
        menus(); window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
        start()
    }
    func applicationShouldHandleReopen(_: NSApplication, hasVisibleWindows: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }

    func start() {
        web.loadHTMLString("<meta charset=utf-8><style>body{font:17px/1.5 'Avenir Next';background:#2b6152;color:#fff;display:grid;place-content:center;height:90vh;text-align:center}p{max-width:25rem;color:#dfeae4}h2{font:700 34px 'DIN Alternate'}</style><h2>Starting</h2><p>If macOS asks whether PrintOS may use your Documents folder, press Allow. Your designs are in there.</p>", baseURL: nil)
        if let far = Bundle.main.object(forInfoDictionaryKey: "PrintOSAddress") as? String, let url = URL(string: far) { home = url; web.load(URLRequest(url: url, timeoutInterval: 12)); return }
        let info = Bundle.main.infoDictionary ?? [:], folder = info["PrintOSFolder"] as? String ?? ""
        server.executableURL = URL(fileURLWithPath: info["PrintOSPython"] as? String ?? "/usr/bin/python3")
        server.arguments = ["-m", "app", "--window"]; server.currentDirectoryURL = URL(fileURLWithPath: folder)
        var env = ProcessInfo.processInfo.environment; env["PATH"] = info["PrintOSPath"] as? String; env["PYTHONDONTWRITEBYTECODE"] = "1"; server.environment = env
        let log = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".printos/window.log")
        FileManager.default.createFile(atPath: log.path, contents: nil)
        server.standardInput = keep; server.standardOutput = said; server.standardError = try? FileHandle(forWritingTo: log) // the server ends when this input closes, so also if the window crashes
        said.fileHandleForReading.readabilityHandler = { pipe in
            let text = String(decoding: pipe.availableData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines); pipe.readabilityHandler = nil
            DispatchQueue.main.async {
                guard let url = URL(string: text), url.host == "127.0.0.1" else {
                    if (try? String(contentsOf: log, encoding: .utf8))?.contains("No module named app") == true { // macOS hides the folder's contents, so Python finds nothing
                        self.say("PrintOS may not use your Documents folder", "Your designs are in there. Turn it on in System Settings, under Privacy & Security, Files & Folders, PrintOS. Then open PrintOS again.")
                        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders")!); return
                    }
                    return self.say("PrintOS did not start", "It looked for \(folder). What went wrong is in ~/.printos/window.log")
                }
                self.home = url; self.web.load(URLRequest(url: url))
            }
        }
        do { try server.run() } catch { say("PrintOS did not start", error.localizedDescription) }
    }
    func say(_ title: String, _ text: String) { let a = NSAlert(); a.messageText = title; a.informativeText = text; a.runModal() }

    // Only our own page is shown here; a link to anywhere else opens in the browser.
    func webView(_: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if url.scheme == "printos-again" { decisionHandler(.cancel); reload(); return }
        if url.absoluteString == "about:blank" || url.host == home?.host && url.port == home?.port { return decisionHandler(.allow) }
        if action.navigationType == .linkActivated, ["https", "http"].contains(url.scheme) { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }
    func webView(_: WKWebView, didFailProvisionalNavigation _: WKNavigation!, withError error: Error) {
        if (error as NSError).code == NSURLErrorCancelled || server.isRunning { return }
        web.loadHTMLString("<meta charset=utf-8><style>body{font:17px/1.5 'Avenir Next';background:#2b6152;color:#fff;display:grid;place-content:center;justify-items:center;height:90vh;text-align:center}p{max-width:25rem;color:#dfeae4}h2{font:700 34px 'DIN Alternate'}a{background:#fff;color:#14302a;border-radius:8px;padding:10px 18px;font-weight:600;text-decoration:none}</style><h2>PrintOS does not answer</h2><p>Open PrintOS on the Mac your designs are on, turn on “On your phone” there, and check that Tailscale is on here.</p><a href='printos-again:'>Try again</a>", baseURL: nil)
    }
    func webView(_: WKWebView, runOpenPanelWith wanted: WKOpenPanelParameters, initiatedByFrame _: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel(); panel.allowsMultipleSelection = wanted.allowsMultipleSelection
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }
    // The page of another Mac hands over a file to print: Bambu Studio opens here, one copy for each file, started with it (see app/bambu.py).
    func userContentController(_: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host == home?.host, let given = message.body as? [String: String],
              let name = given["name"].map({ ($0 as NSString).lastPathComponent }), name.hasSuffix(".3mf"), !name.hasPrefix("."), let data = given["data"].flatMap({ Data(base64Encoded: $0) }) else { return replyHandler(nil, "That is not a file to print") }
        guard let bambu = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.bambulab.bambu-studio") else { return replyHandler(nil, "Bambu Studio is not on this Mac") }
        let mark = SHA256.hash(data: data).prefix(6).map { String(format: "%02x", $0) }.joined()
        let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".printos/opened/\(mark)"), file = folder.appendingPathComponent(name)
        if let there = running("MacOS/BambuStudio \(file.path)") { there.activate(options: [.activateAllWindows]); return replyHandler(true, nil) }
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            if !FileManager.default.fileExists(atPath: file.path) { try data.write(to: file, options: .atomic) } // what was saved from Bambu Studio since is kept
        } catch { return replyHandler(nil, error.localizedDescription) }
        let how = NSWorkspace.OpenConfiguration(); how.arguments = [file.path]; how.createsNewApplicationInstance = true
        NSWorkspace.shared.openApplication(at: bambu, configuration: how) { _, error in DispatchQueue.main.async { replyHandler(error == nil, error?.localizedDescription) } }
    }
    func running(_ words: String) -> NSRunningApplication? {
        let ps = Process(), out = Pipe(); ps.executableURL = URL(fileURLWithPath: "/bin/ps"); ps.arguments = ["-axo", "pid=,command="]; ps.standardOutput = out
        guard (try? ps.run()) != nil else { return nil }
        let line = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self).split(separator: "\n").first { $0.hasSuffix(words) }
        return line.flatMap { $0.split(separator: " ").first }.flatMap { pid_t($0) }.flatMap { NSRunningApplication(processIdentifier: $0) }
    }
    func webViewWebContentProcessDidTerminate(_: WKWebView) { reload() }

    // Quitting ends what Claude or the slicer is doing, so that is asked first.
    func applicationShouldTerminate(_: NSApplication) -> NSApplication.TerminateReply {
        guard server.isRunning, let home, let key = home.fragment, let url = URL(string: "http://127.0.0.1:\(home.port ?? 0)/api/busy") else { return .terminateNow }
        var ask = URLRequest(url: url, timeoutInterval: 3); ask.setValue(key, forHTTPHeaderField: "X-Key")
        URLSession.shared.dataTask(with: ask) { data, _, _ in
            let busy = ((data.flatMap { try? JSONSerialization.jsonObject(with: $0) }) as? [String: [String]])?["busy"] ?? []
            DispatchQueue.main.async {
                if busy.isEmpty { return NSApp.reply(toApplicationShouldTerminate: true) }
                let a = NSAlert(); a.messageText = "PrintOS is still working"; a.informativeText = "Quitting stops it. What was finished is kept."
                a.addButton(withTitle: "Keep working"); a.addButton(withTitle: "Quit")
                NSApp.reply(toApplicationShouldTerminate: a.runModal() == .alertSecondButtonReturn)
            }
        }.resume()
        return .terminateLater
    }
    func applicationWillTerminate(_: Notification) { if server.isRunning { server.terminate(); server.waitUntilExit() } }

    @objc func reload() { if let home { web.load(URLRequest(url: URL(string: "about:blank")!)); web.load(URLRequest(url: home)) } }
    @objc func bigger() { web.pageZoom = min(2, web.pageZoom + 0.1) }
    @objc func smaller() { web.pageZoom = max(0.6, web.pageZoom - 0.1) }
    func menus() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [(String, Selector, String)]) { let m = NSMenu(title: title), top = NSMenuItem(); for (t, s, k) in items { m.addItem(NSMenuItem(title: t, action: s, keyEquivalent: k)) }; top.submenu = m; bar.addItem(top) }
        menu("PrintOS", [("Hide PrintOS", #selector(NSApplication.hide(_:)), "h"), ("Quit PrintOS", #selector(NSApplication.terminate(_:)), "q")])
        menu("Edit", [("Undo", Selector(("undo:")), "z"), ("Redo", Selector(("redo:")), "Z"), ("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")])
        menu("View", [("Reload", #selector(reload), "r"), ("Bigger", #selector(bigger), "+"), ("Smaller", #selector(smaller), "-")])
        menu("Window", [("Close", #selector(NSWindow.performClose(_:)), "w"), ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m")])
        NSApp.mainMenu = bar
    }
}
