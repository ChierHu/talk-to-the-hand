#!/bin/sh
# Bundle the module into one executable (dist/main) and the archive the
# registry takes (dist/archive.tar.gz), along with the simulated robot (cell/)
# and the web page (app/).
# Run ./setup.sh first.
cd `dirname $0`

VENV_NAME="venv"
PYTHON="$VENV_NAME/bin/python"

if ! $PYTHON -m pip install pyinstaller -Uqq; then
    exit 1
fi

./cell/fetch_meshes.sh || exit 1
$PYTHON cell/make_things.py || exit 1

$PYTHON -m PyInstaller --onefile --collect-all viam --hidden-import="googleapiclient" src/main.py

tar -czvf dist/archive.tar.gz meta.json ./dist/main ./cell ./app
