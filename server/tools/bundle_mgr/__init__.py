"""Akaine 7.3.1 Content Bundle Matrix Builder, Validator, and Publisher."""

CATALOGUE_PATHS = ('songs/songlist', 'songs/packlist', 'songs/unlocks')
DEFAULT_PART_LIMIT = 256 * 1024 * 1024
DEFAULT_DELTA_CUTOFF = 0.70
DEFAULT_ALLOWED_CDN_HOSTS: tuple[str, ...] = ()
