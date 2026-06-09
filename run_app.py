"""PyInstaller entry point — imports the real app from the reviewer package."""

from reviewer.app import main

raise SystemExit(main())
