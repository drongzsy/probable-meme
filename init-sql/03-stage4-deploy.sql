USE sim_workspace;

SET @migration_sql = IF(
  (SELECT COUNT(*) FROM information_schema.columns
   WHERE table_schema = DATABASE() AND table_name = 'deploy_task' AND column_name = 'confirmed_by') = 0,
  'ALTER TABLE deploy_task ADD COLUMN confirmed_by INT NULL',
  'SELECT 1'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

SET @migration_sql = IF(
  (SELECT COUNT(*) FROM information_schema.columns
   WHERE table_schema = DATABASE() AND table_name = 'deploy_task' AND column_name = 'confirmed_at') = 0,
  'ALTER TABLE deploy_task ADD COLUMN confirmed_at DATETIME NULL',
  'SELECT 1'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

SET @migration_sql = IF(
  (SELECT COUNT(*) FROM information_schema.columns
   WHERE table_schema = DATABASE() AND table_name = 'deploy_task' AND column_name = 'risk_confirmed_by') = 0,
  'ALTER TABLE deploy_task ADD COLUMN risk_confirmed_by INT NULL',
  'SELECT 1'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

SET @migration_sql = IF(
  (SELECT COUNT(*) FROM information_schema.columns
   WHERE table_schema = DATABASE() AND table_name = 'deploy_task' AND column_name = 'risk_confirmed_at') = 0,
  'ALTER TABLE deploy_task ADD COLUMN risk_confirmed_at DATETIME NULL',
  'SELECT 1'
);
PREPARE migration_stmt FROM @migration_sql;
EXECUTE migration_stmt;
DEALLOCATE PREPARE migration_stmt;

CREATE TABLE IF NOT EXISTS device_write_lock (
  device_id INT NOT NULL PRIMARY KEY,
  task_id INT NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_device_write_lock_device FOREIGN KEY (device_id) REFERENCES device(id),
  CONSTRAINT fk_device_write_lock_task FOREIGN KEY (task_id) REFERENCES deploy_task(id)
) ENGINE=InnoDB;
