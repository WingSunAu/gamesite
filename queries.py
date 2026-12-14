"""
Team Goobers - every SQL statement the UI runs.

Each entry has:
  id       short name used in the report's SQL/Purpose table (S = simple,
           C = complex, U = update / CRUD)
  kind     simple | complex | crud
  page     which UI page runs it
  purpose  plain-English description for the report
  sql      the statement, with named parameters like %(userID)s
  example  sample parameter values (used to build 04_queries.sql and the tests)

Values typed or picked in the UI are always passed as parameters, never
pasted into the SQL string, so nothing is hardcoded and nothing can be
injected.
"""

Q = {}


def add(id, kind, page, purpose, sql, example=None):
    Q[id] = dict(id=id, kind=kind, page=page, purpose=purpose,
                 sql=sql.strip(), example=example or {})


# --------------------------------------------------------------------------
# Lookups used to fill dropdowns (not listed in the report table)
# --------------------------------------------------------------------------
add('L1', 'lookup', 'all', 'All users for the "acting as" dropdown.',
    "SELECT userID, username FROM User ORDER BY username")
add('L2', 'lookup', 'all', 'Users who hold a given role (moderators, admins).',
    """SELECT u.userID, u.username
       FROM User u JOIN Gets g ON g.userID = u.userID
                   JOIN Role r ON r.roleID = g.roleID
       WHERE r.roleName = %(roleName)s
       ORDER BY u.username""", {'roleName': 'Moderator'})
add('L3', 'lookup', 'all', 'All games for dropdowns.',
    "SELECT gameID, title, platform FROM VideoGame ORDER BY title")
add('L4', 'lookup', 'all', 'Distinct platforms for the platform filter.',
    "SELECT DISTINCT platform FROM VideoGame ORDER BY platform")
add('L5', 'lookup', 'all', 'All roles.', "SELECT roleID, roleName FROM Role ORDER BY roleID")
add('L6', 'lookup', 'guest', 'All guest sessions.',
    "SELECT sessionID FROM UnregisteredUser ORDER BY sessionID")

# --------------------------------------------------------------------------
# Simple queries
# --------------------------------------------------------------------------
add('S1', 'simple', 'Guest', 'Searches our games by part of a title and an optional platform, sorted by title. This is how guests and users browse games.',
    """SELECT gameID, title, platform, releaseDate
       FROM VideoGame
       WHERE title LIKE CONCAT('%%', %(keyword)s, '%%')
         AND (%(platform)s = '' OR platform = %(platform)s)
       ORDER BY title""", {'keyword': 'the', 'platform': ''})

add('S2', 'simple', 'Game page', 'Shows one game\'s details when anyone opens a game.',
    "SELECT title, platform, releaseDate, description FROM VideoGame WHERE gameID = %(gameID)s",
    {'gameID': 1})

add('S3', 'simple', 'Game page', 'Lists every review for one game with the reviewer\'s username, highest rating first (Review x User).',
    """SELECT u.username, r.rating, r.title, r.description
       FROM Review r, User u
       WHERE r.userID = u.userID AND r.gameID = %(gameID)s
       ORDER BY r.rating DESC, u.username""", {'gameID': 1})

add('S4', 'simple', 'User', 'Shows a user\'s game library, which is every game they own (Owns x VideoGame).',
    """SELECT v.gameID, v.title, v.platform, v.releaseDate
       FROM Owns o, VideoGame v
       WHERE o.gameID = v.gameID AND o.userID = %(userID)s
       ORDER BY v.title""", {'userID': 1})

add('S5', 'simple', 'User', 'Shows a user\'s wishlist (Wishlists x VideoGame).',
    """SELECT v.gameID, v.title, v.platform
       FROM Wishlists w, VideoGame v
       WHERE w.gameID = v.gameID AND w.userID = %(userID)s
       ORDER BY v.title""", {'userID': 1})

add('S6', 'simple', 'User', 'Shows a user\'s friends. Friendships are only stored once with the smaller ID first, so the query checks both columns.',
    """SELECT u.userID, u.username
       FROM IsFriendsWith f, User u
       WHERE (f.userID1 = %(userID)s AND u.userID = f.userID2)
          OR (f.userID2 = %(userID)s AND u.userID = f.userID1)
       ORDER BY u.username""", {'userID': 1})

add('S7', 'simple', 'User', 'Shows the reviews written by one user.',
    """SELECT r.gameID, v.title AS game, r.rating, r.title, r.description
       FROM Review r, VideoGame v
       WHERE r.gameID = v.gameID AND r.userID = %(userID)s
       ORDER BY v.title""", {'userID': 1})

add('S8', 'simple', 'Admin', 'Counts the games on each platform (GROUP BY).',
    """SELECT platform, COUNT(*) AS games
       FROM VideoGame
       GROUP BY platform
       ORDER BY games DESC, platform""")

add('S9', 'simple', 'Guest', 'Shows the games guests looked at the most (Views x VideoGame with GROUP BY).',
    """SELECT v.title, v.platform, COUNT(*) AS guestViews
       FROM Views vw, VideoGame v
       WHERE vw.gameID = v.gameID
       GROUP BY v.gameID, v.title, v.platform
       ORDER BY guestViews DESC, v.title
       LIMIT 10""")

# --------------------------------------------------------------------------
# Complex queries (3+ tables, GROUP BY with aggregates, nested queries)
# --------------------------------------------------------------------------
add('C1', 'complex', 'Guest', 'Shows the top-rated games with at least N reviews, and you can pick one platform. It shows the average rating, the number of reviews, and how many users own each game (using a correlated nested query). This answers "Which game got the highest rating?"',
    """SELECT v.title, v.platform,
              ROUND(AVG(r.rating), 2) AS avgRating,
              COUNT(*) AS reviews,
              (SELECT COUNT(*) FROM Owns o WHERE o.gameID = v.gameID) AS owners
       FROM VideoGame v
       JOIN Review r ON r.gameID = v.gameID
       WHERE (%(platform)s = '' OR v.platform = %(platform)s)
       GROUP BY v.gameID, v.title, v.platform
       HAVING COUNT(*) >= %(minReviews)s
       ORDER BY avgRating DESC, reviews DESC, v.title""",
    {'platform': '', 'minReviews': 2})

add('C2', 'complex', 'User', 'Recommends games that a user\'s friends own and the user doesn\'t own yet, with how many friends own each one and who they are. It joins IsFriendsWith, User, Owns, and VideoGame, uses NOT IN on a nested query, and groups by game.',
    """SELECT v.title, v.platform,
              COUNT(*) AS friendsWhoOwn,
              GROUP_CONCAT(u.username ORDER BY u.username SEPARATOR ', ') AS friends
       FROM IsFriendsWith f
       JOIN User u ON u.userID = IF(f.userID1 = %(userID)s, f.userID2, f.userID1)
       JOIN Owns o ON o.userID = u.userID
       JOIN VideoGame v ON v.gameID = o.gameID
       WHERE %(userID)s IN (f.userID1, f.userID2)
         AND v.gameID NOT IN (SELECT gameID FROM Owns WHERE userID = %(userID)s)
       GROUP BY v.gameID, v.title, v.platform
       ORDER BY friendsWhoOwn DESC, v.title""", {'userID': 4})

add('C3', 'complex', 'User', 'Shows everything a user is allowed to do and which of their roles gives them each permission. It joins five tables (User, Gets, Role, Grants, and Permission). This answers "What do users, moderators, and admins have access to?"',
    """SELECT p.command AS permission,
              GROUP_CONCAT(DISTINCT r.roleName ORDER BY r.roleID SEPARATOR ', ') AS fromRoles
       FROM User u
       JOIN Gets g        ON g.userID = u.userID
       JOIN Role r        ON r.roleID = g.roleID
       JOIN Grants gr     ON gr.roleID = r.roleID
       JOIN Permission p  ON p.permissionID = gr.permissionID
       WHERE u.userID = %(userID)s
       GROUP BY p.permissionID, p.command
       ORDER BY p.permissionID""", {'userID': 8})

add('C4', 'complex', 'Moderator', 'For one moderator, shows the users they regulate who wrote reviews at or below a rating they pick, with how many of those reviews each user has and their lowest rating. It joins Regulates, User, and Review and groups by user.',
    """SELECT u.userID, u.username,
              COUNT(*) AS lowReviews,
              MIN(r.rating) AS lowestRating
       FROM Regulates g
       JOIN User u   ON u.userID = g.regulateeID
       JOIN Review r ON r.userID = u.userID
       WHERE g.regulatorID = %(modID)s
         AND r.rating <= %(maxRating)s
       GROUP BY u.userID, u.username
       ORDER BY lowReviews DESC, u.username""", {'modID': 16, 'maxRating': 3})

add('C5', 'complex', 'Admin', 'Shows games that people have wishlisted but nobody has reviewed yet (NOT EXISTS), with how many users wishlisted each one. Admins can use this to decide what games to feature.',
    """SELECT v.title, v.platform, COUNT(*) AS wishlistedBy
       FROM VideoGame v
       JOIN Wishlists w ON w.gameID = v.gameID
       WHERE NOT EXISTS (SELECT * FROM Review r WHERE r.gameID = v.gameID)
         AND (%(platform)s = '' OR v.platform = %(platform)s)
       GROUP BY v.gameID, v.title, v.platform
       ORDER BY wishlistedBy DESC, v.title""", {'platform': ''})

add('C6', 'complex', 'Admin', 'Shows the guests who signed up, how many games each one looked at as a guest, and how many games they own now. It joins RegistersAs, User, and UnregisteredUser, with nested counts from Views and Owns.',
    """SELECT u.username, ra.sessionID,
              (SELECT COUNT(*) FROM Views vw WHERE vw.sessionID = ra.sessionID) AS viewedAsGuest,
              (SELECT COUNT(*) FROM Owns o WHERE o.userID = u.userID) AS ownsNow
       FROM RegistersAs ra
       JOIN User u ON u.userID = ra.userID
       JOIN UnregisteredUser s ON s.sessionID = ra.sessionID
       ORDER BY viewedAsGuest DESC, u.username""")

add('C7', 'complex', 'Admin', 'Shows the users with at least N reviews, their average rating, and how many of the games they reviewed they actually own (nested IN).',
    """SELECT u.username,
              COUNT(*) AS reviews,
              ROUND(AVG(r.rating), 2) AS avgGiven,
              SUM(r.gameID IN (SELECT o.gameID FROM Owns o WHERE o.userID = u.userID)) AS reviewedAndOwned
       FROM User u
       JOIN Review r ON r.userID = u.userID
       GROUP BY u.userID, u.username
       HAVING COUNT(*) >= %(minReviews)s
       ORDER BY reviews DESC, avgGiven DESC""", {'minReviews': 2})

# --------------------------------------------------------------------------
# CRUD (INSERT / UPDATE / DELETE)
# --------------------------------------------------------------------------
add('U1', 'crud', 'Guest', 'Starts a new guest session (INSERT UnregisteredUser).',
    "INSERT INTO UnregisteredUser (sessionID) VALUES (%(sessionID)s)",
    {'sessionID': 'session_id=demo00001'})
add('U2', 'crud', 'Game page', 'Saves that a guest session looked at a game. INSERT IGNORE skips it if they already looked at that game.',
    "INSERT IGNORE INTO Views (sessionID, gameID) VALUES (%(sessionID)s, %(gameID)s)",
    {'sessionID': 'session_id=demo00001', 'gameID': 2})
add('U3', 'crud', 'User', 'Registers a new account (INSERT User). The UI then runs U4 to give it the User role, and U5 if it came from a guest session.',
    "INSERT INTO User (username, password, email) VALUES (%(username)s, %(password)s, %(email)s)",
    {'username': 'demo_user', 'password': '$2b$12$placeholderHashDemoUser0000000000000000000000000000', 'email': 'demo@goobers.dev'})
add('U4', 'crud', 'User / Admin', 'Gives a user a role (INSERT Gets).',
    "INSERT INTO Gets (roleID, userID) VALUES (%(roleID)s, %(userID)s)", {'roleID': 1, 'userID': 1})
add('U5', 'crud', 'User', 'Links a new account to the guest session it signed up from (INSERT RegistersAs).',
    "INSERT INTO RegistersAs (userID, sessionID) VALUES (%(userID)s, %(sessionID)s)",
    {'userID': 1, 'sessionID': 'session_id=demo00001'})
add('U6', 'crud', 'Admin', 'Takes a role away from a user (DELETE Gets).',
    "DELETE FROM Gets WHERE roleID = %(roleID)s AND userID = %(userID)s", {'roleID': 2, 'userID': 16})
add('U7', 'crud', 'User', 'Writes a review (INSERT Review). The key stops a user from reviewing the same game twice.',
    """INSERT INTO Review (userID, gameID, rating, title, description)
       VALUES (%(userID)s, %(gameID)s, %(rating)s, NULLIF(%(title)s, ''), NULLIF(%(description)s, ''))""",
    {'userID': 1, 'gameID': 3, 'rating': 5, 'title': 'Loved it', 'description': 'Great game.'})
add('U8', 'crud', 'User', 'Edits your own review (UPDATE Review).',
    """UPDATE Review SET rating = %(rating)s, title = NULLIF(%(title)s, ''), description = NULLIF(%(description)s, '')
       WHERE userID = %(userID)s AND gameID = %(gameID)s""",
    {'userID': 1, 'gameID': 3, 'rating': 4, 'title': 'Still good', 'description': 'Changed my mind a bit.'})
add('U9', 'crud', 'User / Moderator', 'Deletes a review (DELETE Review). Users can delete their own, and moderators can delete anyone\'s.',
    "DELETE FROM Review WHERE userID = %(userID)s AND gameID = %(gameID)s", {'userID': 1, 'gameID': 3})
add('U10', 'crud', 'User', 'Adds a game to your library (INSERT Owns).',
    "INSERT INTO Owns (userID, gameID) VALUES (%(userID)s, %(gameID)s)", {'userID': 1, 'gameID': 3})
add('U11', 'crud', 'User', 'Adds a game to your wishlist (INSERT Wishlists).',
    "INSERT INTO Wishlists (userID, gameID) VALUES (%(userID)s, %(gameID)s)", {'userID': 1, 'gameID': 5})
add('U12', 'crud', 'User', 'Removes a game from your wishlist (DELETE Wishlists).',
    "DELETE FROM Wishlists WHERE userID = %(userID)s AND gameID = %(gameID)s", {'userID': 1, 'gameID': 5})
add('U13', 'crud', 'User', 'Adds a friend (INSERT IsFriendsWith). The trigger stores the smaller ID first and stops you from adding yourself.',
    "INSERT INTO IsFriendsWith (userID1, userID2) VALUES (%(userID)s, %(friendID)s)", {'userID': 1, 'friendID': 9})
add('U14', 'crud', 'User', 'Removes a friend (DELETE IsFriendsWith) and checks both column orders.',
    """DELETE FROM IsFriendsWith
       WHERE (userID1 = %(userID)s AND userID2 = %(friendID)s)
          OR (userID1 = %(friendID)s AND userID2 = %(userID)s)""", {'userID': 1, 'friendID': 9})
add('U15', 'crud', 'Admin', 'Adds a new game (INSERT VideoGame).',
    """INSERT INTO VideoGame (title, platform, releaseDate, description)
       VALUES (%(title)s, %(platform)s, NULLIF(%(releaseDate)s, ''), NULLIF(%(description)s, ''))""",
    {'title': 'Hollow Knight: Silksong', 'platform': 'PC', 'releaseDate': '2025-09-04', 'description': 'The sequel to Hollow Knight.'})
add('U16', 'crud', 'Admin', 'Edits a game\'s details (UPDATE VideoGame).',
    """UPDATE VideoGame SET title = %(title)s, platform = %(platform)s,
              releaseDate = NULLIF(%(releaseDate)s, ''), description = NULLIF(%(description)s, '')
       WHERE gameID = %(gameID)s""",
    {'gameID': 31, 'title': 'Hollow Knight: Silksong', 'platform': 'Nintendo Switch', 'releaseDate': '2025-09-04', 'description': 'The sequel to Hollow Knight.'})
add('U17', 'crud', 'Admin', 'Deletes a game (DELETE VideoGame). ON DELETE CASCADE also removes its reviews, owners, wishlist entries, and views.',
    "DELETE FROM VideoGame WHERE gameID = %(gameID)s", {'gameID': 31})
add('U18', 'crud', 'Moderator', 'Starts regulating a user (INSERT Regulates). The trigger stops you from regulating yourself.',
    "INSERT INTO Regulates (regulatorID, regulateeID) VALUES (%(modID)s, %(userID)s)", {'modID': 16, 'userID': 14})
add('U19', 'crud', 'Admin', 'Gives a role a permission (INSERT Grants).',
    "INSERT INTO Grants (roleID, permissionID) VALUES (%(roleID)s, %(permissionID)s)", {'roleID': 1, 'permissionID': 3})
add('U20', 'crud', 'Admin', 'Takes a permission away from a role (DELETE Grants).',
    "DELETE FROM Grants WHERE roleID = %(roleID)s AND permissionID = %(permissionID)s", {'roleID': 1, 'permissionID': 3})
add('U21', 'crud', 'Admin', 'Deletes a user account (DELETE User). Cascades remove their reviews, library, wishlist, friendships, roles, and Regulates rows.',
    "DELETE FROM User WHERE userID = %(userID)s", {'userID': 17})
add('U22', 'crud', 'Admin', 'Changes a user\'s email (UPDATE User). The CHECK constraint rejects an email that isn\'t formatted right.',
    "UPDATE User SET email = %(email)s WHERE userID = %(userID)s", {'userID': 1, 'email': 'angelmiulkie.new@gmail.com'})

# Extra lookups for the permission screens
add('L7', 'lookup', 'admin', 'Permission matrix: which roles have which permission.',
    """SELECT p.permissionID, p.command,
              MAX(gr.roleID = 1) AS userRole, MAX(gr.roleID = 2) AS moderatorRole, MAX(gr.roleID = 3) AS adminRole
       FROM Permission p LEFT JOIN Grants gr ON gr.permissionID = p.permissionID
       GROUP BY p.permissionID, p.command ORDER BY p.permissionID""")
add('L8', 'lookup', 'admin', 'Users with their roles.',
    """SELECT u.userID, u.username, u.email,
              GROUP_CONCAT(r.roleName ORDER BY r.roleID SEPARATOR ', ') AS roles
       FROM User u LEFT JOIN Gets g ON g.userID = u.userID LEFT JOIN Role r ON r.roleID = g.roleID
       GROUP BY u.userID, u.username, u.email ORDER BY u.userID""")
add('L9', 'lookup', 'moderator', 'All reviews of one game, for moderators.',
    """SELECT r.userID, u.username, r.gameID, r.rating, r.title, r.description
       FROM Review r JOIN User u ON u.userID = r.userID
       WHERE r.gameID = %(gameID)s ORDER BY r.rating, u.username""", {'gameID': 1})
add('L10', 'lookup', 'moderator', 'Users a moderator regulates.',
    """SELECT u.userID, u.username FROM Regulates g JOIN User u ON u.userID = g.regulateeID
       WHERE g.regulatorID = %(modID)s ORDER BY u.username""", {'modID': 16})
add('L11', 'lookup', 'all', 'All permissions.', "SELECT permissionID, command FROM Permission ORDER BY permissionID")
