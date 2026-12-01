# Instalacja System Aegis

Skopiuj folder `System-Aegis` do `Barotrauma/LocalMods/` lub skorzystaj z
[paczki Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3844829974).
Włącz pakiet **System Aegis** i uruchom grę ponownie. Wymagane jest zgodne
**Lua for Barotrauma / LuaCs na kliencie i serwerze**.

[Komendy tworzenia przedmiotów](spawn-commands.txt) · [Sloty i moduły](MODULES.md)

Bojowy multitool Aegis powstaje w fabrykatorze z kompozytowego multitoola, 2 stopów
tytanowo-aluminiowych, 2 miedzi, 1 FPGA i 1 fulgurium.
Broń zajmuje dwie ręce, a po schowaniu jeden zwykły slot.

- Pierwszy slot zasila broń, tarczę, narzędzia i latarkę. W drugim umieść wkład tarczy.
- Zasilanie: jedno ogniwo baterii lub pręt paliwowy.
- Ikonka slotu Aegisa przedstawia baterię i pręt paliwowy.
- W panelu Aegis włącz zadawanie obrażeń, aby zezwolić na strzały i tarczę.
- Tryb spawania, cięcia lub gaśnicy wybierz w panelu Aegis.
- Bot sam wybiera funkcję techniczną albo walkę/samoobronę, niezależnie
  od ręcznego checkboxa gracza. Zapisane ustawienie checkboxa pozostaje bez zmian.
- Jakość broni daje 1 / 2 / 3 / 4 odbicia pierścieni.
- Obrażenia sojuszników podlegają ustawieniu friendly fire rozgrywki.

Podgląd animacji: [grafika i animacje](combat-assets/preview.html).
Od wersji 1.1.10 wystrzał używa wybranego rezonatora plazmowego (próbka 3),
a łuk — natywnej animacji Electricity i cząstek ElectricShock z cewki wyładowczej.
Wersja 1.1.7 mocuje początek stożka latarki do obracającego się korpusu broni,
także podczas pionowego celowania i zmiany kierunku patrzenia.
Balans: [config.lua](../System-Aegis/Lua/AegisCombat/config.lua).
Broń ma przestrzenne dźwięki broni i trafień, impuls odpychający NPC oraz
pulsujący pierścień ze śladem energii. Wersja 1.1.5 skraca ładowanie do 0,10 s
i przerwę po strzale do 0,28 s: około 20% więcej strzałów przy trzymaniu spustu.
Broń ma natywny celownik przy celowaniu. Wersja 1.1.6 daje jej własny dźwięk
wyładowania kondensatora, mocniejszy rozbłysk trafienia i o 15% większe odpychanie.
Trafienie postaci lub powierzchni ma 15% szansy na łańcuch prądu do maksymalnie
trzech innych postaci. Każdy przeskok ma zasięg 90 jednostek i wymaga wolnej
drogi; ściany go blokują. Jeden pocisk może wywołać jeden łańcuch, bez ponownego
trafiania tych samych postaci. Pierwsze porażenie daje 1 oparzenia i 0,2 s
ogłuszenia; każde następne jest o 25% słabsze. Friendly fire podlega ustawieniom
rozgrywki. Serwer rozstrzyga losowanie. Platformy, schody i kolizje naprawcze
zniszczonych ścian nie odbijają pierścieni; pełne ściany i zamknięte włazy nadal tak.
Podgląd dźwięków: [odsłuch efektów](combat-assets/audio/preview.html).
W multiplayer serwer i wszyscy gracze powinni mieć tę samą wersję moda.
Wersja 1.1.4 zmienia dźwięki na krótkie, cięższe wystrzały i suche wyładowania,
łączy całe zasilanie w jednym slocie i pozwala botom samodzielnie się bronić.

Po aktualizacji zastąp stary folder moda i uruchom grę ponownie. Samo
`reloadlua` nie przeładowuje definicji XML celownika ani dźwięków.
Diagnostyka w konsoli F3: `aegis_status` (bez prefiksu `lua`).
Wynik pokazuje tryb, skuteczne zezwolenie na walkę, wspólne źródło zasilania,
błąd rysowania i dopuszczenie zwykłego ogniwa baterii.
LuaCs: https://github.com/evilfactory/LuaCsForBarotrauma
