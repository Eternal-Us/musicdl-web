"""音源登记表：名称、显示名、分组、默认是否勾选。

真正的可用列表取自 musicdl 的 MusicClientBuilder.REGISTERED_MODULES，
这里只负责给它们配中文名和分组，未知的一律归到「其他」。
"""

CN_MAINLAND = {
    "NeteaseMusicClient": "网易云音乐",
    "QQMusicClient": "QQ音乐",
    "KuwoMusicClient": "酷我音乐",
    "MiguMusicClient": "咪咕音乐",
    "KugouMusicClient": "酷狗音乐",
    "QianqianMusicClient": "千千静听",
    "SodaMusicClient": "汽水音乐",
    "BodianMusicClient": "波点音乐",
    "BilibiliMusicClient": "哔哩哔哩",
    "FiveSingMusicClient": "5sing",
    "StreetVoiceMusicClient": "街声",
    "MOOVMusicClient": "MOOV",
    "JooxMusicClient": "JOOX",
    "KKWSMusicClient": "KKBOX",
    "GequbaoMusicClient": "歌曲宝",
    "GequhaiMusicClient": "歌曲海",
    "GequkeMusicClient": "歌曲客",
    "BuguyyMusicClient": "布谷音乐",
    "MyFreeMP3MusicClient": "MyFreeMP3",
    "MGMP3MusicClient": "MGMP3",
    "XiagebaMusicClient": "下歌吧",
    "YinyuedaoMusicClient": "音乐岛",
    "YinyuekuMusicClient": "音乐库",
    "JBSouMusicClient": "JB搜",
    "SgogoMusicClient": "搜狗音乐",
    "HTQYYMusicClient": "好听轻音乐",
    "MP3JuiceMusicClient": "MP3Juice",
    "TwoT58MusicClient": "2T58",
    "XiaoBaiMusicClient": "小白音乐",
    "XMFWAVMusicClient": "熊猫无损",
    "MituMusicClient": "米兔音乐",
    "FangpiMusicClient": "放屁音乐",
    "HeishanMusicClient": "黑山音乐",
    "LeedodoMusicClient": "乐哆哆",
    "TuneHubMusicClient": "TuneHub",
    "FMAMusicClient": "FMA",
    "FiveSongMusicClient": "五首歌",
}

GLOBAL = {
    "SpotifyMusicClient": "Spotify",
    "AppleMusicClient": "Apple Music",
    "TIDALMusicClient": "TIDAL",
    "QobuzMusicClient": "Qobuz",
    "DeezerMusicClient": "Deezer",
    "YouTubeMusicClient": "YouTube Music",
    "JioSaavnMusicClient": "JioSaavn",
    "SoundCloudMusicClient": "SoundCloud",
    "JamendoMusicClient": "Jamendo",
    "AudiusMusicClient": "Audius",
    "ITunesMusicClient": "iTunes",
    "CCMixterMusicClient": "ccMixter",
    "OpenGameArtMusicClient": "OpenGameArt",
    "WikimediaCommonsMusicClient": "维基共享",
    "SunoMusicClient": "Suno",
}

RADIO = {
    "XimalayaMusicClient": "喜马拉雅",
    "LizhiMusicClient": "荔枝FM",
    "QingtingMusicClient": "蜻蜓FM",
    "LRTSMusicClient": "懒人听书",
    "GDStudioMusicClient": "GD音乐台",
}

# 默认勾选：实测能出 flac/mp3 直链、速度可接受的四个
DEFAULT_SOURCES = [
    "NeteaseMusicClient",
    "QQMusicClient",
    "KuwoMusicClient",
    "MiguMusicClient",
]


def label_of(name: str) -> str:
    return CN_MAINLAND.get(name) or GLOBAL.get(name) or RADIO.get(name) or name.removesuffix("MusicClient")


def group_of(name: str) -> str:
    if name in CN_MAINLAND:
        return "国内平台"
    if name in GLOBAL:
        return "海外平台"
    if name in RADIO:
        return "电台/音声"
    return "其他"


def registered() -> list[str]:
    from musicdl.modules import MusicClientBuilder

    return list(MusicClientBuilder.REGISTERED_MODULES.keys())


def catalog() -> list[dict]:
    out = []
    for name in registered():
        out.append(
            {
                "name": name,
                "label": label_of(name),
                "group": group_of(name),
                "default": name in DEFAULT_SOURCES,
            }
        )
    order = {"国内平台": 0, "海外平台": 1, "电台/音声": 2, "其他": 3}
    out.sort(key=lambda x: (order.get(x["group"], 9), not x["default"], x["label"]))
    return out
