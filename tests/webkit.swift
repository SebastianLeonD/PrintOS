import AppKit
import WebKit

// Opens a page in Safari's engine, without a window, and prints its text once the parts are there or after eight seconds.
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let setup = WKWebViewConfiguration()
setup.websiteDataStore = .nonPersistent()
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 390, height: 844), configuration: setup)
web.load(URLRequest(url: URL(string: CommandLine.arguments[1])!))
var left = 16
Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in
    web.evaluateJavaScript("document.body.innerText + ' tags ' + document.querySelectorAll('.tag').length") { text, _ in
        left -= 1
        let text = text as? String ?? ""
        if left == 0 || !text.isEmpty && !text.hasSuffix("tags 0") { print(text); exit(0) }
    }
}
app.run()
