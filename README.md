# Studio czcionek

Porównanie czcionek zrobionych przez różne modele AI: od promptu, przez ślepą ocenę, do wyników. Wszystko w jednym oknie przeglądarki.

## Uruchomienie

Potrzebny jest Python 3.10–3.14. Pobierz repozytorium, a potem uruchom plik z folderu `studio/`:

- **Mac:** kliknij dwukrotnie `start.command`
- **Windows:** kliknij dwukrotnie `start.bat`
- **Terminal:** `python3 studio/start.py`

Jeśli Mac zablokuje plik pobrany z internetu, uruchom aplikację z terminala.

Pierwsze uruchomienie instaluje potrzebne biblioteki (około minuty, wymaga internetu). Okno terminala musi zostać otwarte podczas pracy.

## Cztery kroki

1. **Przygotuj.** Wybierz modele, tematy i liczbę wersji każdej czcionki.
2. **Generuj.** Kopiuj prompt do czatu i wklejaj odpowiedź. Każda czcionka to trzy wiadomości w jednej rozmowie. Aplikacja sprawdza odpowiedź od razu. Jeśli czat ją uciął, zachowuje gotowe znaki i daje prompt, który prosi tylko o brakujące.
3. **Oceń.** Na tym komputerze albo u innych osób: wyślij im jeden plik HTML, a potem wczytaj pliki z ocenami, które odeślą. W wysyłanym pliku nie ma nazw modeli.
4. **Wyniki.** Porównanie modeli, podgląd czcionek i plik CSV do Excela.

## Zasady badania

- Wszystkie modele dostają identyczne prompty w trzech częściach.
- Po zapisaniu pierwszej odpowiedzi nie można zmienić opisu tematu, a po ocenieniu czcionki nie można jej zmienić.
- Odmowy, brakujące znaki i liczba potrzebnych wiadomości są częścią wyników.
- Osoba, która wkleja odpowiedzi i chce też oceniać, nie powinna włączać opcji „Pokaż wygląd”. Wygląd czatu też może zdradzić autora czcionki, więc najlepiej, żeby oceniał ktoś inny.

## Dane

Wszystko jest zapisywane w folderze `studio/dane/`. Kopia tego folderu to kopia wszystkich badań. Usunięte badania trafiają do `studio/dane/_usuniete/`. Ten folder nie trafia do repozytorium, bo zawiera podpisy i odpowiedzi oceniających.

## Dla programistów

Serwer: `studio/app/` (Python, bez frameworka, dostępny tylko z tego komputera). Interfejs: `studio/web/` (zwykły JavaScript, bez budowania). Treść promptów: `studio/app/prompts.py`. Rozmiary i liczba zdań: `CONFIG` w `studio/app/store.py`, dla nowych badań.

Testy (po pierwszym uruchomieniu aplikacji, w folderze `studio/`): `.venv/bin/python -m unittest discover tests`
