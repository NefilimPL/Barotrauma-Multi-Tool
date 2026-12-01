# Aktualizacja System Aegis w Steam Workshop

Paczka produkcyjna znajduje się w katalogu `System-Aegis/`.
Manifest zachowuje identyfikator Workshop `3844829974`.

```powershell
python tools/run_tests.py
python tools/validate_content.py --game 'D:/SteamLibrary/steamapps/common/Barotrauma'
python tools/package_mod.py
```

Archiwum zawiera folder `System-Aegis/` i trafia do `output/`.
Aby zaktualizować publikację, użyj tego folderu w narzędziu publikacji
Barotraumy i zaktualizuj istniejący wpis System Aegis.

[Wpis Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3844829974)
