import sys

from .ui import ShapeifyApp


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else argv
    app = ShapeifyApp()
    if args:                                   # python -m shapeify drawing.shapeify
        app.open_path(args[0])
    else:                                      # Photoshop-style start screen
        app.root.after(150, app.show_start_screen)
    app.run()


if __name__ == "__main__":
    main()
