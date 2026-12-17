Put the official PDFs here (at least 3, each 50+ pages).

For every file, fill in its entry in sources.json:
- file_name: exact file name in this folder
- doc_id: short id. Attacks and questions point to these ids: "pmfby" (PMFBY Operational Guidelines), "rbikyc" (RBI KYC Directions), "rbirbc" (RBI Responsible Business Conduct Directions)
- source_url: the official https:// URL you downloaded it from
- issuing_authority, publication_date (as printed on the document)
- verified_by: your name; verification_method: how you checked it

Then run:  python library.py sync
`python library.py template` adds blank entries for new files automatically.
