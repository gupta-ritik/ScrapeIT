# Product requirements
Users: price-conscious Indian shoppers, electronics enthusiasts and repeat grocery shoppers. Core journey: search -> matched product -> retailer offers -> effective total -> retailer checkout or watchlist. No checkout/payment processing in MVP.

P0: searchable catalog, category routing, provider statuses, exact variant matching, purchase links, filters, sortable prices, timestamps, responsive UI, anonymous search. P1: authenticated saved products, historical observations, alerts, coupon/card offer rules, AI assistant. P2: Android, extension, basket optimization, forecasting, international currencies. Services and B2B are deferred.

Acceptance: query returns correct schema even if one provider fails; missing price never treated as zero; unverified variants are separated; links lead to approved domains; stale offers visibly labeled; users can disable alerts and delete accounts. Offline fixtures must carry a DEMO label. No invented savings, ratings, stock or history.
