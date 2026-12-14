# Team Goobers: Video Game Library and User Reviews Database

This is our final project for CSS 475. It is a MySQL database that keeps track of the video games users own, the games on their wishlist, their friends, and the reviews they write. It has four kinds of users: guests, registered users, moderators, and administrators. We also built a small web UI in Python with Flask, and every query in our report can be run from it.

## What's in our submission

| File | What it is |
|---|---|
| `sql/01_create_schema.sql` | Creates the `video_game_db` database with all 14 tables, keys, CHECK constraints, and triggers |
| `sql/02_populate.sql` | Our sample data: 16 users, 30 games, 27 reviews, and rows in every other table |
| `sql/03_tests.sql` | Our 57 checks, which print PASS or FAIL. Anything they change gets rolled back |
| `sql/04_queries.sql` | Every query the UI uses: simple (S1–S9), complex (C1–C7), and CRUD (U1–U22). The CRUD examples are rolled back too |
| `sql/TeamGoobers_Final.sql` | All four files above in one script |
| `ui/` | Our web UI (`app.py`, `queries.py`, `templates/`, `requirements.txt`) and our tests (`test_app.py`) |

## 1. Setting up the database

You need MySQL 8.0 or newer. The easiest way is to run our combined script:

```
mysql -u root -p < sql/TeamGoobers_Final.sql
```

You can also run the four files in order (01, 02, 03, then 04). At the end of 03 you should see 57 passed and 0 failed.

If you are using a hosted database like FreeDB, the host gives you one database and doesn't let you make your own. In that case, delete the `DROP DATABASE`, `CREATE DATABASE`, and `USE video_game_db;` lines at the top of 01, and the `USE video_game_db;` lines in 02 through 04. Then import the files into the database the host gave you and point the UI at it with the settings in the next step. This is what we did for our FreeDB proof of concept.

## 2. Running the UI

You need Python 3.10 or newer. Install what the app needs first:

```
cd ui
pip install -r requirements.txt
```

The app reads its database settings from environment variables, so nothing about the connection is hardcoded. If you leave one out, it uses the default below.

| Variable | Default |
|---|---|
| `DB_HOST` | `127.0.0.1` |
| `DB_PORT` | `3306` |
| `DB_USER` | `root` |
| `DB_PASSWORD` | *(empty)* |
| `DB_NAME` | `video_game_db` |

On macOS or Linux:
```
DB_PASSWORD=yourpassword python app.py
```
On Windows (PowerShell):
```
$env:DB_PASSWORD="yourpassword"; python app.py
```

Once it's running, open **http://127.0.0.1:5000** in your browser.

## 3. Using the UI

We didn't build a real login, so each page has a dropdown in the top right where you pick which account to use. The page switches as soon as you pick someone, and there are buttons for our demo accounts so you don't have to scroll through the list. Each role has its own page:

| Page | What you can do there | Queries |
|---|---|---|
| **Browse** (guests) | Start a guest session, search games by title and platform, open a game (the view gets logged), and see the top-rated and most viewed games | S1, S2, S3, S9, C1, U1, U2 |
| **Players** | Register (and link an old guest session), manage your library, wishlist, and friends, see games your friends own, write, edit, and delete reviews, and see your permissions | S4–S7, C2, C3, U3–U5, U7–U14 |
| **Moderation** | See low reviews from the users you regulate, start regulating a user, and delete any review | C4, U9, U18 |
| **Admin** | Add, edit, and delete games, change emails, give and remove roles, delete users, grant and revoke permissions, and run reports | S8, C5, C6, C7, U4, U6, U15–U17, U19–U22 |

For the demo we use `pixelwing` as the regular user since they have the most friends, `mod_marcus` as the moderator, and `goober_admin` as the admin.

Each section has small tags like S4 or U11 that match the query IDs in our report. At the bottom of every page you can open "Show the SQL behind this page" to see the exact statements that ran. If something gets stopped by a constraint or a trigger, like adding yourself as a friend or typing a bad email, the page tells you why instead of crashing. Messages show up in the top right corner, and the page stays where you were scrolled after you submit a form. Deleting a game or a user asks you to confirm first since it also deletes everything tied to it.

## 4. Resetting the data

Run `sql/01_create_schema.sql` and then `sql/02_populate.sql` again. The first file drops the whole database and rebuilds it, so everything goes back to our original sample data.

## 5. Running our tests

We wrote tests in `ui/test_app.py` that go through the whole app. They rebuild the database from `sql/TeamGoobers_Final.sql` first, so they always start from our sample data. Run them from the `ui` folder with the same database settings you use for the app:

```
pip install pytest
DB_PASSWORD=yourpassword pytest -v
```

There are 72 tests and they check:

- the 57 PASS/FAIL checks in our SQL script all pass
- every lookup, simple, and complex query runs and returns rows
- every page loads for each role, with and without filters
- every CRUD action (U1 to U22) works from the UI and actually changes the right rows, including the cascades when a game or user is deleted
- bad input gets stopped by our CHECK constraints, triggers, and keys, and the page says why

The tests change the data, so run step 4 again before you use the UI after testing.

## How our code is organized

- `ui/queries.py` has every SQL statement in one place, each with an ID, what it's for, and the page that uses it. Values from the page are always passed in as parameters, so nothing is hardcoded and nobody can inject SQL.
- `ui/app.py` has the Flask routes. One `/do` route runs every INSERT, UPDATE, and DELETE and shows an error message if a constraint stops it.
- `ui/templates/` has one HTML page for each role, plus a shared layout. The game covers are made in CSS from each game's title and platform, so there are no image files.
- `ui/static/fonts/` has the two fonts we use (Bricolage Grotesque and Figtree, both under the free OFL license), so the app looks the same without internet.
- `ui/test_app.py` has our tests (see step 5).
- `sql/04_queries.sql` is made from `queries.py`, so the SQL file, the UI, and our report all use the exact same statements.
