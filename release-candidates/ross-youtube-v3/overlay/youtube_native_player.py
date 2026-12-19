"""Native adapter for a single service-owned player; not a registered route."""
class NativePlayer:
    def __init__(self, player, kodi, profile):
        self.player, self.kodi, self.profile = player, kodi, profile
        self.dispatched = False

    def is_playing(self):
        return self.player.isPlaying()

    def source(self):
        return self.player.getPlayingFile()

    def multiple(self):
        return (not self.player.isPlayingVideo()
                or self.kodi.PlayList(self.kodi.PLAYLIST_VIDEO).size()>1
                or self.kodi.PlayList(self.kodi.PLAYLIST_MUSIC).size()>1)

    def dispatch(self, source):
        if self.dispatched or self.profile() != 'ross' or self.is_playing():
            raise RuntimeError('Player unavailable')
        if self.kodi.PlayList(self.kodi.PLAYLIST_VIDEO).size()>0 or self.kodi.PlayList(self.kodi.PLAYLIST_MUSIC).size()>0:
            raise RuntimeError('Playlist not empty')
        self.player.consume_starts()
        self.dispatched = True
        self.player.play(source)

    def stop(self):
        if self.dispatched and self.profile() == 'ross':
            self.player.stop()
        self.dispatched = False

