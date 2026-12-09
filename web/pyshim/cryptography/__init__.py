"""Stand-in for the parts of `cryptography` pdfminer uses (AES-CBC), backed by pycryptodome.

The real package does not load under Pyodide in every environment; only the browser build uses this."""
