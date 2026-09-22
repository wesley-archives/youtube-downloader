import yt_dlp
import os


class _FilteredLogger:
    def debug(self, msg, *args, **kwargs):
        pass

    def warning(self, msg, *args, **kwargs):
        text = str(msg)
        if 'JavaScript runtime' in text or 'js-runtimes' in text:
            return
        print(f"WARNING: {text}")

    def error(self, msg, *args, **kwargs):
        print(f"ERROR: {msg}")


class YoutubeMp4Downloader:

    def __init__(self):
        self.download_dir = os.path.join(os.path.dirname(__file__), '..', 'downloads')

        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)

        self.ydl_opts = {
            'format': 'bestvideo+bestaudio/best',
            'outtmpl': os.path.join(self.download_dir, '%(title)s.%(ext)s'),
            'quiet': False,
            'no_warnings': False,
            'noprogress': False,
            'noplaylist': True,
            'logger': _FilteredLogger(),
        }

    def _download(self, url, index=None, total=None):
        prefix = f"({index}/{total}) " if index is not None and total is not None else ""
        print(f"Fetching info for {url}...")
        print(f"Downloading {prefix}{url}...")
        with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
            ydl.download([url])
        print(f"✔ Download finished. Files in: {self.download_dir}")

    def downloadFromPlaylist(self, url):
        print(f"Fetching playlist info for {url}...")
        playlist_opts = self.ydl_opts.copy()
        playlist_opts['noplaylist'] = False
        with yt_dlp.YoutubeDL(playlist_opts) as ydl:
            ydl.download([url])
        print(f"✔ Playlist download finished. Files in: {self.download_dir}")

    def downloadFromUrl(self, url):
        self._download(url)

    def downloadFromSearch(self, query):
        print(f"Searching for '{query}'...")
        search_opts = self.ydl_opts.copy()
        search_opts['default_search'] = 'ytsearch'
        with yt_dlp.YoutubeDL(search_opts) as ydl:
            ydl.download([query])
        print(f"✔ Download finished. Files in: {self.download_dir}")

    def downloadFromFileByTitle(self, file):
        with open(file, 'r') as f:
            for line in f:
                title = line.strip()
                if title:
                    self.downloadFromSearch(title)

    def downloadFromFileByUrl(self, file):
        with open(file, 'r') as f:
            for line in f:
                url = line.strip()
                if url:
                    self.downloadFromUrl(url)
