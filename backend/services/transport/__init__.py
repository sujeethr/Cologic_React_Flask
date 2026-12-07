"""Transport quotes -> trips -> bill (docs/transport_trips_design.md, docs/transport_decisions.md).

rules.py    the brief's rules, copied as is (rate check, money at End, buckets, what to do)
pricing.py  price-book suggestions: a trip's rate and each extra's rate (agreement > city rate > vehicle rate)
eway.py     e-way bill generate / verify through a GST provider (adapter; off until a provider is set up)
"""
