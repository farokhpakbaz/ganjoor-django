from core.models import (
    GanjoorCategory,
    GanjoorPoem,
    GanjoorPoet,
    GanjoorVerse,
)


class CoreFixtureMixin:
    def create_poetry_fixture(self):
        self.poet = GanjoorPoet.objects.create(name="Hafez")
        self.category = GanjoorCategory.objects.create(poet=self.poet, title="Ghazals")
        self.poem = GanjoorPoem.objects.create(
            category=self.category, title="First Poem", url="poem-1"
        )
        self.verse = GanjoorVerse.objects.create(
            poem=self.poem, order=1, position=0, text="A verse"
        )
