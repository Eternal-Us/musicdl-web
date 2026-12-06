#!/usr/bin/env python3
"""Export fnOS trim.music playlists into a JSON file the musicdl-web app can read.

Read-only: copies the SQLite files to /tmp, reads them, writes one JSON file.
Runs as root from a systemd timer (needs access to the trim.music appdata dir).
"""
import json
import os
import shutil
import sqlite3
import tempfile
import time

SRC = os.environ.get("FNOS_MUSIC_DB", "/usr/local/apps/@appdata/trim.music/db")
OUT = os.environ.get("FNOS_PLAYLISTS_OUT", "")  # 必填：音乐库目录下的 .fnos-playlists.json
TMP = os.environ.get("FNOS_EXPORT_TMP", "/tmp/fnos-db-export")

TRACK_SQL = """
    select t.id as track_id, t.title as title, t.duration_ms as duration_ms,
           af.path as path, af.suffix as suffix, af.bitrate as bitrate,
           (select group_concat(a.name, ' / ')
              from track_artist ta join artist a on a.id = ta.artist_id
             where ta.track_id = t.id order by ta.artist_order) as artists,
           {album_expr} as album
      from playlist_track pt
      join track t on t.id = pt.track_id
      left join audio_file af on af.id = t.audio_file_id
     where pt.playlist_id = ?
     order by pt.added_at
"""


def album_expr(conn):
    try:
        cols = {row[1] for row in conn.execute("pragma table_info(album)")}
    except sqlite3.Error:
        return "NULL"
    if "name" in cols:
        return "(select al.name from album al where al.id = t.album_id)"
    return "NULL"


def main():
    if not OUT:
        raise SystemExit("请设置 FNOS_PLAYLISTS_OUT=<音乐库目录>/.fnos-playlists.json")
    os.makedirs(TMP, exist_ok=True)
    for name in ("music.db", "music.db-wal", "music.db-shm"):
        src = os.path.join(SRC, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(TMP, name))
    conn = sqlite3.connect(os.path.join(TMP, "music.db"))
    conn.row_factory = sqlite3.Row
    sql = TRACK_SQL.format(album_expr=album_expr(conn))

    playlists = []
    for pl in conn.execute("select id, name, created_at, updated_at from playlist order by created_at"):
        tracks = []
        for row in conn.execute(sql, (pl["id"],)):
            tracks.append({
                "track_id": row["track_id"],
                "title": row["title"] or "",
                "artists": row["artists"] or "",
                "album": row["album"] or "",
                "suffix": (row["suffix"] or "").lower(),
                "bitrate": row["bitrate"] or 0,
                "duration_ms": row["duration_ms"] or 0,
                "path": row["path"] or "",
            })
        playlists.append({
            "id": pl["id"],
            "name": pl["name"],
            "created_at": pl["created_at"],
            "count": len(tracks),
            "tracks": tracks,
        })
    conn.close()

    payload = {"exported_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "playlists": playlists}
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(OUT), prefix=".fnos-playlists.", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT)
    try:
        os.chown(OUT, 1000, 1001)
    except OSError:
        pass
    print("exported %d playlists -> %s" % (len(playlists), OUT))


if __name__ == "__main__":
    main()
