# datashare

Minimal file upload/download over HTTP. No password, no HTTPS, no dependencies (Python 3.11+ stdlib only).
Use only in a trusted network.

## Start

With Docker (runs as user 1000, `./data` is mounted into the container):

    mkdir -p data
    docker compose up -d --build

`data/` must be writable for user 1000.

Without Docker:

    python3 app/app.py

Runs on port 8888, files are stored in `data/`.
Options: `--port`, `--host`, `--data`.

## Usage

Browser: `http://<vm-ip>:8888/`

- Drag files or whole folders onto the page, or use the pick buttons. Folder structure is kept.
- Click a folder to open it, "ZIP" downloads a folder as archive.
- Click a file to preview it (images and text, text is cut off after 500 KB). "Download" saves the file.

Command line:

    curl -T file.zip http://<vm-ip>:8888/files/
    curl -T file.zip http://<vm-ip>:8888/files/sub/dir/file.zip
    find mydir -type f -exec curl -s -T {} "http://<vm-ip>:8888/files/{}" \;
    curl -OJ http://<vm-ip>:8888/files/file.zip
    curl -OJ http://<vm-ip>:8888/files/mydir
    curl -X DELETE http://<vm-ip>:8888/files/mydir

The `find` example needs names without spaces or special characters, use the browser otherwise.
Existing files are never overwritten: `file.zip` becomes `file (1).zip`. Uploading into an existing folder merges.
Empty folders are not transferred on upload.

## API

- `GET /api/files?path=<dir>` - JSON list (name, type, size, mtime)
- `GET /files/<path>` - download file, or ZIP if path is a folder
- `PUT /files/<path>` - upload (raw body), missing folders are created
- `DELETE /files/<path>` - delete file or folder
