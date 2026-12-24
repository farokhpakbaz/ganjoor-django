from django.db import models

# Keep in sync with ganjoor_search_key() in migration 0009. Search keys are
# disposable; never normalize the text displayed to readers.
_IGNORED = " \t\n\r\u00a0\u200c\u200d\u202fـٰ" + "".join(
    chr(i) for i in range(0x64B, 0x660)
)
_TABLE = str.maketrans("يىك", "ییک", _IGNORED)


def search_key(text):
    return text.translate(_TABLE).lower()


class SearchKey(models.Func):
    function = "ganjoor_search_key"
    output_field = models.TextField()
