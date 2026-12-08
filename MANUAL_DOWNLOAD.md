# Manual Download / Blocked Sources

The following official agricultural sources could not be automatically ingested (due to bot blocking, connection resets, or legacy non-Unicode Kannada fonts). The chatbot works cleanly with the verified ingested corpus in `data/docs/`, and you can optionally place English versions of these into `data/docs/` and re-run `scripts/ingest.py`.

- **Groundnut Diseases: Tikka Leaf Spot**: https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d1.html
  - Reason: Failed after 3 attempts: Client error '404 Not Found' for url 'https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d1.html'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404
- **Groundnut Diseases: Rust**: https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d2.html
  - Reason: Failed after 3 attempts: Client error '404 Not Found' for url 'https://agritech.tnau.ac.in/crop_protection/groundnut_diseases/groundnut_d2.html'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404
- **ICAR-IIHR Horticultural Crop Protection Portal**: https://iihr.res.in/
  - Reason: HTTP 403 Forbidden for automated requests
- **UAS Dharwad Agriculture Portal**: https://uasd.edu/
  - Reason: Remote host closed connection without response
- **UAS Bangalore Package of Practices 2025 (Kannada legacy font)**: https://www.uasbangalore.edu.in/wp-content/uploads/2026/06/POP-Final-Book-2025.pdf
  - Reason: Uses legacy non-Unicode Kannada font encoding (Nudi/ASCII glyph mapping) unreadable by pypdf
