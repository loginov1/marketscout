# Writing a source plugin

A plugin is a `.py` file in a folder listed under `[plugins] paths` in your config. It defines
`SOURCES = [MySource]`, where `MySource` subclasses `marketscout.sources.base.Source`:

```python
from marketscout.models import Listing
from marketscout.sources.base import Query, Source


class MySource(Source):
    name = "mysite"
    description = "Example marketplace"
    official = True              # set False if it does not use a documented, permitted API
    markets = ("ES",)            # countries it can search; empty = any
    secrets = ()                 # names of keys it needs (marketscout.secrets.get)

    def search(self, q: Query) -> list[Listing]:
        # call the site's API with q.text, q.min_price / q.max_price (home currency), q.condition…
        return [Listing(source=self.name, source_id="123", title="…", url="https://…",
                        price=100.0, currency="EUR", shipping=0.0, marketplace="ES",
                        item_country="ES", condition="used")]

    def details(self, source_id: str) -> Listing:   # optional
        ...


SOURCES = [MySource]
```

Packages can instead declare an entry point in the group `marketscout.sources`.

The repository only ships sources built on official APIs. Respect each site's terms of service in
your own plugins; you are responsible for what they do.
