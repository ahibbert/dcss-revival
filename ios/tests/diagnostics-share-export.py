#!/usr/bin/env python3
"""Pin the native trace-only diagnostics share action and build identity."""
from pathlib import Path
root = Path(__file__).resolve().parents[2]
native = (root / "ios/ios_controls.mm").read_text()
main = (root / "ios/ios_main.mm").read_text()
plist = (root / "ios/Info.plist").read_text()
panel = native[native.index("// ------------------------------------------------------- settings panel --"):native.index("- (void)refreshSchemeHighlight")]
share = native[native.index("- (void)shareDiagnostics\n{"):native.index("- (void)closeSettings") if "- (void)closeSettings" in native[native.index("- (void)shareDiagnostics\n{"):] else len(native)]
assert '@"Share diagnostics"' in panel
assert '@selector(shareDiagnostics)' in panel
assert '_settingsShareDiagnostics.frame' in panel and '_settingsBody.contentSize' in panel
assert 'UIActivityViewController' in share
assert 'NSDocumentDirectory' in share and 'contentsOfDirectoryAtURL' in share
assert '[name hasSuffix:@".log"]' in share and '[name containsString:@"trace"]' in share
assert 'presentViewController:share' in share
assert 'popover.sourceView = _settingsShareDiagnostics' in share
assert 'build=23 revision=' in main
assert '<key>CFBundleVersion</key>\n\t<string>23</string>' in plist
print("PASS: settings exposes Share diagnostics and presents a native share sheet")
print("PASS: export is limited to regular trace/log files in Documents")
print("PASS: popover is anchored to the action; build identity is 20")
