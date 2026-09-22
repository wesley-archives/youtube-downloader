import yt_dlp
import os
import requests
from mutagen.id3 import ID3, TIT2, TPE1, TALB, APIC, TCON, TDRC, TRCK
from mutagen.mp3 import MP3, HeaderNotFoundError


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


class YoutubeMp3Downloader:

    def __init__(self):
        self.base_download_dir = os.path.join(os.path.dirname(__file__), '..', 'downloads')

        if not os.path.exists(self.base_download_dir):
            os.makedirs(self.base_download_dir)

        self.ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'quiet': False,
            'no_warnings': False,
            'noprogress': False,
            'noplaylist': True,
            'logger': _FilteredLogger(),
        }

    def _get_channel_name(self, info_dict):
        channel = info_dict.get('uploader', 'UnknownChannel')

        if "Topic" in channel:
            channel = channel.replace("Topic", "")

        return channel.replace("  ", " ").strip(" ")

    def _is_music(self, info_dict):
        if not isinstance(info_dict, dict):
            return False

        categories = info_dict.get('categories') or []
        if 'Music' in categories:
            return True

        if info_dict.get('track') or info_dict.get('album') or info_dict.get('artist'):
            return True

        artists = info_dict.get('artists')
        if isinstance(artists, list) and len(artists) > 0:
            return True

        uploader = info_dict.get('uploader') or ''
        channel = info_dict.get('channel') or ''
        for name in (uploader, channel):
            if 'Topic' in name:
                return True
            if 'VEVO' in name:
                return True

        return False

    def _parse_music_metadata(self, info_dict):
        title = info_dict.get('track') or info_dict.get('title') or 'Unknown Title'

        artist = info_dict.get('artist')
        if not artist:
            artists = info_dict.get('artists')
            if isinstance(artists, list) and artists:
                first = artists[0]
                artist = first.get('name') if isinstance(first, dict) else str(first)
            else:
                artist = info_dict.get('creator') or info_dict.get('uploader')

        album = info_dict.get('album')

        raw_title = info_dict.get('title') or ''
        if (not info_dict.get('track') or not info_dict.get('artist')) and ' - ' in raw_title:
            possible_artist, possible_title = raw_title.split(' - ', 1)
            if not info_dict.get('artist') and not info_dict.get('artists'):
                artist = (artist or possible_artist).strip() if artist else possible_artist.strip()
            if not info_dict.get('track'):
                title = possible_title.strip()

        if artist:
            artist = artist.replace(' - Topic', '').replace('-Topic', '').replace('VEVO', '').strip(' -')

        cover_url = info_dict.get('thumbnail')
        thumbnails = info_dict.get('thumbnails') or []
        if thumbnails:
            cover_url = thumbnails[-1].get('url', cover_url)

        return {
            'title': (title or '').strip(),
            'artist': (artist or '').strip(),
            'album': (album or '').strip(),
            'cover_url': cover_url,
            'genre': info_dict.get('genre') or '',
            'year': str(info_dict.get('release_year') or info_dict.get('upload_date', '')[:4] or ''),
            'track': info_dict.get('track_number') or info_dict.get('track_id') or '',
        }

    def _embed_mp3_metadata(self, mp3_path, metadata):
        cover_data, cover_mime = None, 'image/jpeg'
        cover_url = metadata.get('cover_url')
        if cover_url:
            try:
                resp = requests.get(cover_url, timeout=15)
                resp.raise_for_status()
                cover_data = resp.content
                mime = resp.headers.get('Content-Type', 'image/jpeg').split(';')[0]
                cover_mime = 'image/png' if 'png' in mime else 'image/jpeg'
            except Exception as e:
                print(f"Warning: could not download cover: {e}")

        def _fill(tags):
            if metadata.get('title'):
                tags['TIT2'] = TIT2(encoding=3, text=metadata['title'])
            if metadata.get('artist'):
                tags['TPE1'] = TPE1(encoding=3, text=metadata['artist'])
            if metadata.get('album'):
                tags['TALB'] = TALB(encoding=3, text=metadata['album'])
            if metadata.get('genre'):
                tags['TCON'] = TCON(encoding=3, text=metadata['genre'])
            if metadata.get('year'):
                tags['TDRC'] = TDRC(encoding=3, text=metadata['year'])
            if metadata.get('track'):
                tags['TRCK'] = TRCK(encoding=3, text=str(metadata['track']))
            if cover_data:
                tags['APIC'] = APIC(encoding=3, mime=cover_mime, type=3, desc='Cover', data=cover_data)

        try:
            try:
                audio = MP3(mp3_path, ID3=ID3)
                try:
                    audio.add_tags()
                except Exception:
                    pass
                if audio.tags is None:
                    audio.add_tags()
                _fill(audio.tags)
                audio.save()
            except HeaderNotFoundError:
                try:
                    tags = ID3(mp3_path)
                except Exception:
                    tags = ID3()
                _fill(tags)
                tags.save(mp3_path)
            print(f"Metadata added: artist='{metadata.get('artist')}', album='{metadata.get('album')}', cover={'yes' if cover_data else 'no'}")
        except Exception as e:
            print(f"Warning: failed to write metadata to {mp3_path}: {e}")

    def _download_with_channel_subdir(self, url, index=None, total=None):
        ydl_opts = self.ydl_opts.copy()
        info_dict = None

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info_dict = ydl.extract_info(url, download=False)

                if not isinstance(info_dict, dict):
                    raise ValueError(f"Expected 'info_dict' to be a dictionary, got {type(info_dict)}")

                channel_name = self._get_channel_name(info_dict)
                download_dir = os.path.join(self.base_download_dir, channel_name)

                if not os.path.exists(download_dir):
                    os.makedirs(download_dir)

                ydl_opts['outtmpl'] = os.path.join(download_dir, '%(title)s.%(ext)s')

                video_title = info_dict.get('title', 'Unknown Title')
                if index is not None and total is not None:
                    print(f"Downloading ({index}/{total}): {video_title}, by {channel_name}")
                else:
                    print(f"Downloading: {video_title}, by {channel_name}...")

                with yt_dlp.YoutubeDL(ydl_opts) as ydl_dl:
                    try:
                        expected = ydl_dl.prepare_filename(info_dict)
                        mp3_path = os.path.splitext(expected)[0] + '.mp3'
                    except Exception:
                        mp3_path = None
                    ydl_dl.download([url])

                    if not mp3_path or not os.path.exists(mp3_path):
                        mp3_path = self._find_newest_mp3(download_dir)

                if mp3_path and os.path.exists(mp3_path):
                    if self._is_music(info_dict):
                        metadata = self._parse_music_metadata(info_dict)
                        self._embed_mp3_metadata(mp3_path, metadata)
                    else:
                        print("Not music — album/artist/cover metadata skipped.")
                    print(f"✔ Download finished: {mp3_path}")
                else:
                    print(f"✘ Failed: MP3 file not found in {download_dir}")

        except Exception as e:
            title = info_dict.get('title', url) if isinstance(info_dict, dict) else url
            print(f"Error downloading {title}: {e}")

    def _find_newest_mp3(self, download_dir):
        try:
            candidates = [os.path.join(download_dir, f) for f in os.listdir(download_dir) if f.lower().endswith('.mp3')]
            if not candidates:
                return None
            return max(candidates, key=os.path.getmtime)
        except Exception:
            return None

    def downloadFromPlaylist(self, url, start_index=1):
        playlist_opts = self.ydl_opts.copy()
        playlist_opts['noplaylist'] = False
        playlist_opts['extract_flat'] = True

        print("Fetching playlist information, please wait...\n")

        try:
            with yt_dlp.YoutubeDL(playlist_opts) as ydl:
                playlist_info = ydl.extract_info(url, download=False)
                total_videos = len(playlist_info['entries'])

                print(f"{total_videos} videos found in the playlist.")

                if not playlist_info['entries']:
                    print("No videos found in the playlist.")
                    return

                for index, video_info in enumerate(playlist_info['entries'], start=1):
                    if index < start_index:
                        continue

                    video_url = video_info.get('url', video_info.get('webpage_url'))

                    if video_url:
                        print(f"\nProcessing video {index}/{total_videos}, please wait...")

                        try:
                            self._download_with_channel_subdir(f"https://www.youtube.com/watch?v={video_info['id']}", index, total_videos)
                        except Exception as e:
                            print(f"Error downloading video {index}/{total_videos}: {e}")
                    else:
                        print(f"Skipping video {index}/{total_videos}: Unable to extract URL.")

        except Exception as e:
            print(f"An error occurred while downloading playlist: {e}")

    def downloadFromUrl(self, url):
        self._download_with_channel_subdir(url)

    def downloadFromSearch(self, query):
        search_opts = self.ydl_opts.copy()
        search_opts['default_search'] = 'ytsearch'

        with yt_dlp.YoutubeDL(search_opts) as ydl:
            info_dict = ydl.extract_info(query, download=False)
            video_url = info_dict['entries'][0]['webpage_url']
            self._download_with_channel_subdir(video_url)

    def downloadFromFileByTitle(self, file):
        with open(file, 'r') as f:
            lines = f.readlines()
            total_titles = len(lines)

            for index, line in enumerate(lines, start=1):
                title = line.strip()
                if title:
                    print(f"Searching for '{title}' ({index}/{total_titles})")
                    self.downloadFromSearch(title)

    def downloadFromFileByUrl(self, file):
        with open(file, 'r') as f:
            lines = f.readlines()
            total_urls = len(lines)

            for index, line in enumerate(lines, start=1):
                url = line.strip()
                if url:
                    self._download_with_channel_subdir(url, index, total_urls)
