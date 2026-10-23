-- SpinLab — schéma SQLite (section 5.2). Montants en jetons sauf mention _eur ; dates ISO 8601 UTC.
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS tournaments (
  id INTEGER PRIMARY KEY,                  -- identifiant Winamax Expresso(<id>)
  name TEXT NOT NULL,
  stake REAL NOT NULL,                      -- cave totale (1.00, 2.00…)
  buyin REAL NOT NULL,
  fee REAL NOT NULL,
  started_at TEXT NOT NULL,                 -- UTC
  ended_at TEXT,
  multiplier REAL,                          -- prizepool / (3 × buyin net)
  prize_pool REAL,
  hero_place INTEGER,
  hero_won_eur REAL,
  hero_result_eur REAL,                     -- won − stake
  hero_result_chips INTEGER,                -- +1000 / −500 (ou cumul des mains si coupée)
  hand_count INTEGER NOT NULL DEFAULT 0,
  truncated INTEGER NOT NULL DEFAULT 0,
  excluded INTEGER NOT NULL DEFAULT 0,      -- hors totaux (mains analysées)
  ignored INTEGER NOT NULL DEFAULT 0,       -- ni totaux ni mains (freeroll, non Expresso)
  exclusion_reason TEXT,
  has_summary INTEGER NOT NULL DEFAULT 0,
  levels_json TEXT,
  source_file TEXT,
  imported_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tournaments_started ON tournaments(started_at);
CREATE INDEX IF NOT EXISTS idx_tournaments_stake ON tournaments(stake, started_at);

CREATE TABLE IF NOT EXISTS hands (
  id TEXT PRIMARY KEY,                      -- HandId complet #a-b-c
  tournament_id INTEGER NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL,
  played_at TEXT NOT NULL,
  level INTEGER,
  level_sb INTEGER NOT NULL,
  level_bb INTEGER NOT NULL,
  ante INTEGER NOT NULL DEFAULT 0,
  button_seat INTEGER NOT NULL,
  players_count INTEGER NOT NULL,
  board TEXT,
  hero_cards TEXT,
  hero_position TEXT,
  hero_stack_start INTEGER,
  hero_result_chips INTEGER NOT NULL,
  pot_final INTEGER NOT NULL,
  winners TEXT,
  went_to_showdown INTEGER NOT NULL DEFAULT 0,
  allin INTEGER NOT NULL DEFAULT 0,
  hero_decile INTEGER,                      -- tranche de 10 % de la main reçue (1 = meilleures)
  zone TEXT,                                -- HU préflop / 3J préflop / HU postflop / 3J postflop / limpé
  position_zone TEXT,                       -- BTN / SB HU / BB HU / SB 3J / BB 3J
  luck_last_action REAL NOT NULL DEFAULT 0, -- jetons de chance des tapis, méthode last_action
  luck_hero_called REAL NOT NULL DEFAULT 0, -- idem, méthode hero_called
  allin_street TEXT,
  allin_equity REAL,
  allin_won REAL,
  luck_json TEXT                            -- détail des couches à tapis (CEV)
);
CREATE INDEX IF NOT EXISTS idx_hands_tournament ON hands(tournament_id, idx);
CREATE INDEX IF NOT EXISTS idx_hands_played ON hands(played_at);

CREATE TABLE IF NOT EXISTS hand_players (
  hand_id TEXT NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  seat INTEGER NOT NULL,
  stack_start_chips INTEGER NOT NULL,
  stack_start_bb REAL NOT NULL,
  position TEXT NOT NULL,                   -- BTN / SB / BB (HU : SB = bouton)
  shown_cards TEXT,
  result_chips INTEGER NOT NULL,
  is_hero INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (hand_id, name)
);
CREATE INDEX IF NOT EXISTS idx_hand_players_name ON hand_players(name);

CREATE TABLE IF NOT EXISTS actions (
  hand_id TEXT NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
  street TEXT NOT NULL,                     -- preflop / flop / turn / river
  ord INTEGER NOT NULL,
  player TEXT NOT NULL,
  type TEXT NOT NULL,                       -- post_sb / post_bb / post_ante / fold / check / call / bet / raise
  amount INTEGER NOT NULL,                  -- jetons ajoutés par cette action
  to_amount INTEGER,                        -- total misé sur la rue après l'action
  amount_bb REAL NOT NULL,
  pot_before INTEGER NOT NULL,
  to_call INTEGER NOT NULL,
  is_allin INTEGER NOT NULL DEFAULT 0,
  stack_before INTEGER,
  PRIMARY KEY (hand_id, ord)
);

CREATE TABLE IF NOT EXISTS spots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hand_id TEXT NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
  tournament_id INTEGER NOT NULL,
  action_ord INTEGER NOT NULL,
  street TEXT NOT NULL,
  players_in_hand INTEGER NOT NULL,
  hero_position TEXT NOT NULL,
  heads_up INTEGER NOT NULL,
  eff_stack_bb REAL NOT NULL,
  depth_band TEXT NOT NULL,
  facing TEXT NOT NULL,
  facing_size_band TEXT,
  villain TEXT,
  villain_stack_bb REAL,
  villain_deep INTEGER,
  villain_type TEXT,
  pot_bb REAL NOT NULL,
  to_call_bb REAL NOT NULL,
  pot_odds REAL,
  spr REAL,
  hero_hand_class TEXT,
  hero_hand_detail_json TEXT,
  board_texture_json TEXT,
  action_taken TEXT NOT NULL,
  size_taken_pct_pot REAL,
  villain_shown TEXT,
  tables_open INTEGER,
  session_minute INTEGER,
  after_midnight INTEGER,
  post_loss_window INTEGER,
  node_key TEXT NOT NULL,
  features_json TEXT,
  UNIQUE (hand_id, action_ord)
);
CREATE INDEX IF NOT EXISTS idx_spots_node ON spots(node_key);
CREATE INDEX IF NOT EXISTS idx_spots_tournament ON spots(tournament_id);

CREATE TABLE IF NOT EXISTS evaluations (
  spot_id INTEGER NOT NULL REFERENCES spots(id) ON DELETE CASCADE,
  option TEXT NOT NULL,
  ev_chips REAL,
  ev_bb REAL,
  equity REAL,
  required_equity REAL,
  fold_equity_needed REAL,
  fold_equity_observed REAL,
  n_pop INTEGER,
  prior_weight REAL,
  villain_type_used TEXT,
  hypothesis TEXT NOT NULL DEFAULT 'population',   -- population / equilibrium
  detail_json TEXT,
  PRIMARY KEY (spot_id, option, hypothesis)
);

CREATE TABLE IF NOT EXISTS verdicts (
  spot_id INTEGER PRIMARY KEY REFERENCES spots(id) ON DELETE CASCADE,
  verdict TEXT NOT NULL,                    -- mistake / missed_value / good / strong / neutral / borderline
  best_option TEXT,
  delta_ev_bb REAL,
  delta_ev_chips REAL,
  cost_vs_actual_chips REAL,
  leak_family TEXT,
  rule_ids TEXT,
  confidence TEXT,
  villain_type_used TEXT,
  alt_best_equilibrium TEXT,
  alt_ev_equilibrium_bb REAL,
  explanation_text TEXT,
  slots_json TEXT,
  computed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_verdicts_family ON verdicts(leak_family);

CREATE TABLE IF NOT EXISTS villain_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tournament_id INTEGER NOT NULL,
  player TEXT NOT NULL,
  event TEXT NOT NULL,
  street TEXT,
  hand_id TEXT NOT NULL,
  weight REAL NOT NULL DEFAULT 1,
  detail_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_villain_events ON villain_events(tournament_id, player);

CREATE TABLE IF NOT EXISTS villain_labels (
  tournament_id INTEGER NOT NULL,
  player TEXT NOT NULL,
  label TEXT NOT NULL,                      -- rec / reg / unknown
  sublabels TEXT,
  confidence REAL,
  score_rec REAL,
  score_reg REAL,
  evidence_json TEXT,
  PRIMARY KEY (tournament_id, player)
);

CREATE TABLE IF NOT EXISTS villain_memory (
  player TEXT PRIMARY KEY,
  hands INTEGER NOT NULL,
  tournaments INTEGER NOT NULL,
  label_history TEXT,
  stats_json TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS population_stats (
  stake REAL NOT NULL,
  node_key TEXT NOT NULL,
  depth_band TEXT NOT NULL,
  villain_type TEXT NOT NULL,
  metric TEXT NOT NULL,
  successes REAL NOT NULL,
  trials REAL NOT NULL,
  window TEXT NOT NULL,                     -- cumul / 60j / ewma500
  extra_json TEXT,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (stake, node_key, depth_band, villain_type, metric, window)
);

CREATE TABLE IF NOT EXISTS training_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,                     -- preflop / mistake / population / manual
  spot_id INTEGER,
  category TEXT NOT NULL,
  node_key TEXT,
  question_json TEXT NOT NULL,
  answer TEXT NOT NULL,
  ev_table_json TEXT,
  sm2_interval REAL NOT NULL DEFAULT 1,
  sm2_ease REAL NOT NULL DEFAULT 2.5,
  sm2_reps INTEGER NOT NULL DEFAULT 0,
  due_at TEXT NOT NULL,
  history_json TEXT,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_training_due ON training_items(active, due_at);

CREATE TABLE IF NOT EXISTS training_attempts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES training_items(id) ON DELETE CASCADE,
  answered_at TEXT NOT NULL,
  answer TEXT NOT NULL,
  correct INTEGER NOT NULL,
  ev_lost_bb REAL NOT NULL,
  response_ms INTEGER,
  mode TEXT                                  -- normal / pressure / rng / predecision
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  start_at TEXT NOT NULL,
  end_at TEXT NOT NULL,
  tables_max INTEGER,
  games INTEGER NOT NULL,
  result_eur REAL,
  cev REAL,
  rules_json TEXT,
  tilt_signals_json TEXT,
  grade TEXT,
  note TEXT,
  mental_json TEXT
);

CREATE TABLE IF NOT EXISTS luck (
  tournament_id INTEGER NOT NULL REFERENCES tournaments(id) ON DELETE CASCADE,
  component TEXT NOT NULL,                  -- allin_last_action / allin_hero_called / cards / multiplier
  value_chips REAL,
  value_eur REAL,
  PRIMARY KEY (tournament_id, component)
);

CREATE TABLE IF NOT EXISTS weekly_reports (
  week TEXT PRIMARY KEY,
  json TEXT NOT NULL,
  theme TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  kind TEXT NOT NULL,                       -- hypothese / drill / relance / mental / note
  theme TEXT,
  text TEXT NOT NULL,
  data_json TEXT
);

CREATE TABLE IF NOT EXISTS knowledge_versions (
  file TEXT PRIMARY KEY,
  version TEXT NOT NULL,
  date TEXT,
  loaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adapt_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  step TEXT NOT NULL,
  detail_json TEXT,
  duration_ms INTEGER
);

CREATE TABLE IF NOT EXISTS imports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  source TEXT NOT NULL,
  files INTEGER NOT NULL,
  tournaments_new INTEGER NOT NULL,
  hands_new INTEGER NOT NULL,
  hands_duplicate INTEGER NOT NULL,
  detail_json TEXT
);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
