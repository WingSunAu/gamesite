"""
Tests for the Goobers Game Library UI.

They run against a real MySQL database, so start MySQL first, then run:

    pip install pytest
    pytest -v

Before the tests start, the database is rebuilt from TeamGoobers_Final.sql
(in the sql folder next to ui), so every run starts from the same sample data. Set
DB_HOST / DB_PORT / DB_USER / DB_PASSWORD (and DB_SOCKET if you use one)
the same way you do for app.py.

What is covered:
  1. The SQL script itself: all 57 PASS/FAIL checks pass.
  2. Every query in queries.py (lookups, simple, complex, CRUD) runs.
  3. Every page loads for every role, with and without filters.
  4. Every create/update/delete form works and changes the database.
  5. Bad input is rejected by the database and the page says why.
"""
import html as html_lib
import os
import re
import subprocess
from pathlib import Path

import mysql.connector
import pytest

import app as webapp
from queries import Q

HERE = Path(__file__).resolve().parent
SQL_FILE = next(p for p in [HERE.parent / 'sql' / 'TeamGoobers_Final.sql',
                            HERE.parent / 'TeamGoobers_Final.sql',
                            HERE.parent / 'dist' / 'TeamGoobers_Final.sql',
                            HERE / 'TeamGoobers_Final.sql'] if p.exists())

# Demo accounts in the sample data.
PIXELWING, COUCHCOOP, NIGHTOWL = 4, 5, 9
MOD_MARCUS, GOOBER_ADMIN = 16, 8


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
def mysql_cli():
    cmd = ['mysql', '-u', os.environ.get('DB_USER', 'root')]
    if os.environ.get('DB_SOCKET'):
        cmd += ['--socket', os.environ['DB_SOCKET']]
    else:
        cmd += ['-h', os.environ.get('DB_HOST', '127.0.0.1'),
                '-P', os.environ.get('DB_PORT', '3306')]
    if os.environ.get('DB_PASSWORD'):
        cmd.append('-p' + os.environ['DB_PASSWORD'])
    return cmd


@pytest.fixture(scope='module')
def script_output():
    """Rebuild the database from scratch and keep the script's output."""
    with open(SQL_FILE, 'rb') as f:
        out = subprocess.run(mysql_cli(), stdin=f, capture_output=True)
    assert out.returncode == 0, out.stderr.decode()
    return out.stdout.decode()


@pytest.fixture(scope='module')
def client(script_output):
    webapp.app.config['TESTING'] = True
    return webapp.app.test_client()


def one(sql, params=()):
    """Run a check query straight against the database."""
    conn = mysql.connector.connect(**webapp.DB)
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None


def post(client, qid, **fields):
    """Submit one of the app's forms and return the page it lands on."""
    r = client.post('/do', data={'q': qid, 'next': '/', **fields},
                    follow_redirects=True)
    assert r.status_code == 200
    return r.get_data(as_text=True)


def ok(html, qid):
    assert f'class="toast ok" data-q="{qid}"' in html, f'{qid} did not report success'
    assert 'toast error' not in html, re.findall(r'toast error"[^>]*><p>(.*?)</p>', html)


def rejected(html, qid, why=''):
    assert f'class="toast error" data-q="{qid}"' in html, f'{qid} should have been rejected'
    if why:
        msg = html_lib.unescape(re.search(r'toast error"[^>]*><p>(.*?)</p>', html).group(1))
        assert why.lower() in msg.lower(), msg


# ---------------------------------------------------------------------------
# 1. The SQL script's own checks
# ---------------------------------------------------------------------------
def test_sql_script_checks_all_pass(script_output):
    passes = script_output.count('PASS')
    fails = script_output.count('FAIL')
    assert fails == 0, 'some checks in the SQL script failed'
    assert passes == 57


# ---------------------------------------------------------------------------
# 2. Every read query runs and returns rows where it should
# ---------------------------------------------------------------------------
@pytest.mark.parametrize('qid', [k for k, v in Q.items() if v['kind'] != 'crud'])
def test_every_read_query_runs(client, qid):
    with webapp.app.test_request_context('/'):
        cols, rows = webapp.run(qid, **Q[qid]['example'])
    assert cols, f'{qid} returned no columns'
    if qid not in ('C5',):           # C5 can legitimately be empty
        assert rows, f'{qid} returned no rows on the sample data'


def test_every_query_has_a_purpose_and_sql():
    for qid, q in Q.items():
        assert q['sql'].strip(), qid
        assert q['purpose'].strip(), qid
    kinds = [q['kind'] for q in Q.values()]
    assert kinds.count('simple') == 9
    assert kinds.count('complex') == 7
    assert kinds.count('crud') == 22


# ---------------------------------------------------------------------------
# 3. Pages
# ---------------------------------------------------------------------------
PAGES = [
    ('/', ['Find your next game', 'Top rated right now', 'Open pixelwing']),
    ('/guest', ['All games', 'Top rated', 'Most viewed by guests', 'Start a new session']),
    ('/guest?keyword=mario', ['Results for', 'Mario Kart 8 Deluxe', 'Super Mario Odyssey', '2 games']),
    ('/guest?keyword=zzzz', ['No games match that search']),
    ('/guest?tr_platform=PC&min_reviews=1', ['Top rated', 'Hollow Knight']),
    ('/guest?min_reviews=99', ['No games have that many reviews yet']),
    ('/game/1', ['Hollow Knight', 'Reviews', 'from 3 reviews']),
    ('/user', ['Use an account', 'Create an account', 'Demo accounts']),
    (f'/user?uid={PIXELWING}', ['pixelwing', 'Library', 'Wishlist', 'Friends',
                                'Your friends are playing', 'Your reviews', 'Write a review',
                                'What you can do']),
    ('/moderator', ['Signed in as', 'mod_marcus']),
    (f'/moderator?mid={MOD_MARCUS}', ['Low reviews from your players', 'Players you watch']),
    (f'/moderator?mid={MOD_MARCUS}&max_rating=5', ['Low reviews']),
    (f'/moderator?mid={MOD_MARCUS}&game=1', ['Delete review']),
    ('/admin', ['Signed in as', 'goober_admin']),
    (f'/admin?aid={GOOBER_ADMIN}', ['Add a game', 'Permissions', 'Wishlisted but never reviewed',
                                    'Guests who signed up', 'Games per platform']),
    (f'/admin?aid={GOOBER_ADMIN}&edit=1', ['Delete this game', 'Save changes']),
    (f'/admin?aid={GOOBER_ADMIN}&c7_min=1', ['Most active reviewers']),
]


@pytest.mark.parametrize('url,must_have', PAGES)
def test_page_loads(client, url, must_have):
    r = client.get(url)
    assert r.status_code == 200, url
    html = r.get_data(as_text=True)
    for text in must_have:
        assert text.lower() in html.lower(), f'"{text}" missing on {url}'


def test_every_page_shows_its_sql(client):
    for url in ['/guest', '/game/1', f'/user?uid={PIXELWING}',
                f'/moderator?mid={MOD_MARCUS}', f'/admin?aid={GOOBER_ADMIN}']:
        html = client.get(url).get_data(as_text=True)
        assert 'Show the SQL behind this page' in html, url


def test_missing_game_redirects_with_message(client):
    html = client.get('/game/99999', follow_redirects=True).get_data(as_text=True)
    assert "find that game" in html


def test_unknown_action_is_refused(client):
    html = client.post('/do', data={'q': 'DROP', 'next': '/'},
                       follow_redirects=True).get_data(as_text=True)
    assert 'Unknown action' in html


# ---------------------------------------------------------------------------
# 4. Every CRUD action works (U1 to U22)
# ---------------------------------------------------------------------------
def test_U1_U2_guest_session_and_view(client):
    before = one('SELECT COUNT(*) FROM UnregisteredUser')
    r = client.post('/do', data={'q': 'U1', 'next': '/guest'})
    assert one('SELECT COUNT(*) FROM UnregisteredUser') == before + 1
    sid = re.search(r'session=(session_id%3D\w+)', r.headers['Location']).group(1).replace('%3D', '=')
    ok(client.get(r.headers['Location']).get_data(as_text=True), 'U1')
    client.get(f'/game/2?session={sid}')
    client.get(f'/game/2?session={sid}')          # opening twice logs it once
    assert one('SELECT COUNT(*) FROM Views WHERE sessionID=%s AND gameID=2', (sid,)) == 1
    pytest.guest_session = sid


def test_U3_U4_U5_register_links_role_and_session(client):
    html = post(client, 'U3', username='test_user', email='test@goobers.dev',
                password='hunter2', sessionID=pytest.guest_session)
    ok(html, 'U3')
    uid = one("SELECT userID FROM User WHERE username='test_user'")
    assert uid
    assert one("SELECT password FROM User WHERE userID=%s", (uid,)) != 'hunter2', \
        'password should be stored as a hash'
    assert one('SELECT COUNT(*) FROM Gets WHERE userID=%s AND roleID=1', (uid,)) == 1
    assert one('SELECT COUNT(*) FROM RegistersAs WHERE userID=%s', (uid,)) == 1
    pytest.new_uid = uid


def test_U10_add_to_library(client):
    uid = pytest.new_uid
    ok(post(client, 'U10', userID=uid, gameID=3), 'U10')
    assert one('SELECT COUNT(*) FROM Owns WHERE userID=%s AND gameID=3', (uid,)) == 1


def test_U11_U12_wishlist_add_and_remove(client):
    uid = pytest.new_uid
    ok(post(client, 'U11', userID=uid, gameID=5), 'U11')
    assert one('SELECT COUNT(*) FROM Wishlists WHERE userID=%s AND gameID=5', (uid,)) == 1
    ok(post(client, 'U12', userID=uid, gameID=5), 'U12')
    assert one('SELECT COUNT(*) FROM Wishlists WHERE userID=%s AND gameID=5', (uid,)) == 0


def test_U13_U14_friend_add_and_remove(client):
    uid = pytest.new_uid
    ok(post(client, 'U13', userID=uid, friendID=PIXELWING), 'U13')
    # stored once, smaller ID first
    assert one('SELECT COUNT(*) FROM IsFriendsWith WHERE userID1=%s AND userID2=%s',
               (PIXELWING, uid)) == 1
    ok(post(client, 'U14', userID=uid, friendID=PIXELWING), 'U14')
    assert one('SELECT COUNT(*) FROM IsFriendsWith WHERE %s IN (userID1, userID2) '
               'AND %s IN (userID1, userID2)', (uid, PIXELWING)) == 0


def test_C2_recommendations_change_after_adding_a_friend(client):
    uid = pytest.new_uid
    before = client.get(f'/user?uid={uid}').get_data(as_text=True)
    assert 'No suggestions right now' in before
    post(client, 'U13', userID=uid, friendID=PIXELWING)
    after = client.get(f'/user?uid={uid}').get_data(as_text=True)
    assert 'No suggestions right now' not in after


def test_U7_U8_U9_review_write_edit_delete(client):
    uid = pytest.new_uid
    ok(post(client, 'U7', userID=uid, gameID=3, rating=5, title='Loved it',
            description='Great game.'), 'U7')
    assert one('SELECT rating FROM Review WHERE userID=%s AND gameID=3', (uid,)) == 5
    ok(post(client, 'U8', userID=uid, gameID=3, rating=2, title='Changed my mind',
            description='Meh.'), 'U8')
    assert one('SELECT rating FROM Review WHERE userID=%s AND gameID=3', (uid,)) == 2
    html = client.get('/game/3').get_data(as_text=True)
    assert 'Changed my mind' in html                       # S3 shows it on the game page
    ok(post(client, 'U9', userID=uid, gameID=3), 'U9')
    assert one('SELECT COUNT(*) FROM Review WHERE userID=%s AND gameID=3', (uid,)) == 0


def test_U15_U16_U17_game_add_edit_delete_cascades(client):
    ok(post(client, 'U15', title='Test Game', platform='PC',
            releaseDate='2025-09-04', description='Made by the tests.'), 'U15')
    gid = one("SELECT gameID FROM VideoGame WHERE title='Test Game'")
    assert gid
    ok(post(client, 'U16', gameID=gid, title='Test Game', platform='Nintendo Switch',
            releaseDate='2025-09-04', description='Edited.'), 'U16')
    assert one('SELECT platform FROM VideoGame WHERE gameID=%s', (gid,)) == 'Nintendo Switch'
    # give it a review, an owner and a wishlist entry, then delete the game
    post(client, 'U7', userID=PIXELWING, gameID=gid, rating=4, title='ok', description='')
    post(client, 'U10', userID=PIXELWING, gameID=gid)
    post(client, 'U11', userID=COUCHCOOP, gameID=gid)
    ok(post(client, 'U17', gameID=gid), 'U17')
    for table in ('VideoGame', 'Review', 'Owns', 'Wishlists'):
        assert one(f'SELECT COUNT(*) FROM {table} WHERE gameID=%s', (gid,)) == 0, table


def test_U18_start_regulating(client):
    ok(post(client, 'U18', modID=MOD_MARCUS, userID=pytest.new_uid), 'U18')
    assert one('SELECT COUNT(*) FROM Regulates WHERE regulatorID=%s AND regulateeID=%s',
               (MOD_MARCUS, pytest.new_uid)) == 1


def test_U19_U20_grant_and_revoke_permission(client):
    pid = one("SELECT permissionID FROM Permission WHERE permissionID NOT IN "
              "(SELECT permissionID FROM Grants WHERE roleID=1) LIMIT 1")
    ok(post(client, 'U19', roleID=1, permissionID=pid), 'U19')
    assert one('SELECT COUNT(*) FROM Grants WHERE roleID=1 AND permissionID=%s', (pid,)) == 1
    ok(post(client, 'U20', roleID=1, permissionID=pid), 'U20')
    assert one('SELECT COUNT(*) FROM Grants WHERE roleID=1 AND permissionID=%s', (pid,)) == 0


def test_U4_U6_give_and_take_role(client):
    uid = pytest.new_uid
    ok(post(client, 'U4', roleID=2, userID=uid), 'U4')
    assert one('SELECT COUNT(*) FROM Gets WHERE userID=%s AND roleID=2', (uid,)) == 1
    ok(post(client, 'U6', roleID=2, userID=uid), 'U6')
    assert one('SELECT COUNT(*) FROM Gets WHERE userID=%s AND roleID=2', (uid,)) == 0


def test_U22_change_email(client):
    ok(post(client, 'U22', userID=pytest.new_uid, email='new@goobers.dev'), 'U22')
    assert one('SELECT email FROM User WHERE userID=%s', (pytest.new_uid,)) == 'new@goobers.dev'


def test_U21_delete_user_cascades(client):
    uid = pytest.new_uid
    ok(post(client, 'U21', userID=uid), 'U21')
    assert one('SELECT COUNT(*) FROM User WHERE userID=%s', (uid,)) == 0
    for table, col in [('Gets', 'userID'), ('Owns', 'userID'), ('RegistersAs', 'userID'),
                       ('Regulates', 'regulateeID'), ('IsFriendsWith', 'userID2')]:
        assert one(f'SELECT COUNT(*) FROM {table} WHERE {col}=%s', (uid,)) == 0, table


# ---------------------------------------------------------------------------
# 5. Bad input is stopped, and the page says why
# ---------------------------------------------------------------------------
def test_rating_of_6_is_rejected(client):
    html = post(client, 'U7', userID=NIGHTOWL, gameID=12, rating=6, title='x', description='')
    rejected(html, 'U7', 'chk_review_rating')
    assert one('SELECT COUNT(*) FROM Review WHERE userID=%s AND gameID=12', (NIGHTOWL,)) == 0


def test_second_review_of_same_game_is_rejected(client):
    gid = one('SELECT gameID FROM Review WHERE userID=%s LIMIT 1', (PIXELWING,))
    rejected(post(client, 'U7', userID=PIXELWING, gameID=gid, rating=3, title='again',
                  description=''), 'U7', 'already reviewed')


def test_friending_yourself_is_stopped_by_trigger(client):
    rejected(post(client, 'U13', userID=PIXELWING, friendID=PIXELWING), 'U13',
             'cannot be friends with themselves')


def test_regulating_yourself_is_stopped_by_trigger(client):
    rejected(post(client, 'U18', modID=MOD_MARCUS, userID=MOD_MARCUS), 'U18',
             'cannot regulate themselves')


def test_bad_email_is_rejected(client):
    rejected(post(client, 'U22', userID=PIXELWING, email='not-an-email'), 'U22', 'chk_user_email')


def test_duplicate_username_is_rejected(client):
    html = post(client, 'U3', username='pixelwing', email='dupe@goobers.dev', password='x')
    rejected(html, 'U3', 'already taken')


def test_review_for_missing_game_is_rejected(client):
    rejected(post(client, 'U7', userID=PIXELWING, gameID=99999, rating=3, title='x',
                  description=''), 'U7', "doesn't exist")


def test_blank_title_for_new_game_is_rejected(client):
    rejected(post(client, 'U15', title='   ', platform='PC', releaseDate='2025-01-01',
                  description=''), 'U15', 'needs a title')


def test_messages_are_plain_english(client):
    html = post(client, 'U11', userID=COUCHCOOP, gameID=7)
    assert 'Added to your wishlist.' in html
    html = post(client, 'U11', userID=COUCHCOOP, gameID=7)
    assert 'already on your wishlist' in html
    post(client, 'U12', userID=COUCHCOOP, gameID=7)


def test_every_crud_query_has_messages():
    for qid, q in Q.items():
        if q['kind'] == 'crud':
            assert qid in webapp.MESSAGES, qid
