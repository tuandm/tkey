from . import prefs, tap


def title(enabled):
    return "VN" if enabled else "EN"


def place_status_item(defaults=None):
    if defaults is None:
        import AppKit

        defaults = AppKit.NSUserDefaults.standardUserDefaults()
    if not defaults.boolForKey_("tkeyStatusItemPlaced"):
        defaults.setDouble_forKey_(300.0, "NSStatusItem Preferred Position Item-0")
        defaults.setBool_forKey_(True, "tkeyStatusItemPlaced")


class MethodChooser:
    def __init__(self, session, save, items, style_item=None):
        self.session = session
        self.save = save
        self.items = items
        self.style_item = style_item
        self.refresh()

    def refresh(self):
        for method, item in self.items.items():
            item.state = int(method == self.session.engine.method)
        if self.style_item is not None:
            self.style_item.state = int(self.session.engine.new_style)

    def choose(self, method):
        if method != self.session.engine.method:
            self.session.set_method(method)
            values = prefs.load()
            values["method"] = method
            self.save(values)
        self.refresh()

    def toggle_new_style(self):
        self.session.set_new_style(not self.session.engine.new_style)
        values = prefs.load()
        values["new_style"] = self.session.engine.new_style
        self.save(values)
        self.refresh()


def run(session):
    import rumps

    place_status_item()
    app = rumps.App("tkey", title=title(session.enabled))

    def toggle(sender):
        session.toggle()

    def refresh(sender):
        app.title = title(session.enabled)

    items = {method: rumps.MenuItem(label) for method, label in
             (("telex", "Telex"), ("vni", "VNI"))}
    style_item = rumps.MenuItem("New style (hoà, thuỷ)")
    chooser = MethodChooser(session=session, save=prefs.save, items=items,
                            style_item=style_item)
    style_item.set_callback(lambda sender: chooser.toggle_new_style())
    for method, item in items.items():
        item.set_callback(lambda sender, method=method: chooser.choose(method))
    app.menu = [rumps.MenuItem("Toggle Vietnamese", callback=toggle),
                items["telex"], items["vni"], style_item]
    timer = rumps.Timer(callback=refresh, interval=0.5)
    event_tap = tap.install(session)
    timer.start()
    app.run()
