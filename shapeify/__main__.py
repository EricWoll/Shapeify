import sys

from .ui import ShapeifyApp


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else argv
    app = ShapeifyApp()
    if args:                                   # python -m shapeify drawing.shapeify
        app.open_path(args[0])
    else:
        # Only the start screen is visible at first; the editor appears once a
        # drawing has been created or opened. Closing the start screen quits.
        app.root.withdraw()
        if not app.show_start_screen(startup=True):
            app.root.destroy()
            return
        app.root.deiconify()
    app.run()


if __name__ == "__main__":
    main()
