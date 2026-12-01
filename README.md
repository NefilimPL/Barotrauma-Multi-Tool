# System Aegis

System Aegis to mod wyposażenia do Barotraumy. Obejmuje bojowy i kompozytowy
multitool, klucz-śrubokręt, odkurzacz z plecakiem oraz kombinezon z osobno
montowanymi modułami. Do gry potrzebne jest zgodne Lua for Barotrauma / LuaCs
na kliencie i serwerze.

[Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3844829974) ·
[Paczka System Aegis 1.8.10](output/System-Aegis-1.8.10.zip) ·
[Dokumentacja](docs/README.md) · [Historia zmian](CHANGELOG.md)

## Instalacja

Zasubskrybuj System Aegis w Workshop lub skopiuj folder `System-Aegis` do
`Barotrauma/LocalMods/`. Włącz jedną kopię pakietu i uruchom grę ponownie.
Podczas instalacji lokalnej zastąp stary katalog w całości.

[Instrukcja instalacji](docs/INSTALL.md) · [Aktualizacja wpisu Workshop](docs/PUBLISH.md)

## Wyposażenie

- Bojowy multitool (`aegiscombattool`) przyjmuje baterię lub pręt paliwowy.
  Wkład `aegisshieldmodule` zapewnia do pięciu blokad pocisków.
- Kompozytowy multitool (`aegiscompositetool`) obsługuje naprawy, spawanie
  i cięcie. Klucz-śrubokręt (`aegiswrenchscrewdriver`) służy do napraw.
- Kombinezon (`aegisservosuit`) przyjmuje baterię i butlę tlenową.
  Moduł serwa pozwala używać ramienia. Wirnik wspomaga pływanie, a kompresor
  uzupełnia tlen w butli w pomieszczeniu z bezpiecznym powietrzem.
- Odkurzacz (`aegisvacuum`) wymaga baterii i założonego plecaka
  (`aegisvacuumpack`).

[Sloty i receptury modułów](docs/MODULES.md) ·
[Panel sterowania](docs/INTERFACE.md) ·
[Kolory frakcji i sprzedawcy](docs/FACTION-COLORS.md) ·
[Odkurzacz i magazyn plecaka](docs/VACUUM.md)

## Szybki test z konsoli

Otwórz konsolę klawiszem **F3** podczas rozgrywki. Wpisz:

```text
enablecheats
spawnitem aegiscombattool inventory 1
spawnitem batterycell inventory 1
```

Włóż baterię do narzędzia i weź je w obie ręce. Menu trybu pojawi się w panelu
Aegis. Zamiast `inventory` użyj `cursor`, aby utworzyć przedmiot w świecie
pod kursorem. Na serwerze komendy wymagają odpowiednich uprawnień.

[Komendy tworzenia wszystkich przedmiotów](docs/spawn-commands.txt)
