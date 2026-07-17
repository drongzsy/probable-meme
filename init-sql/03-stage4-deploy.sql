ALTER TABLE deploy_task
  ADD COLUMN confirmed_by INT NULL,
  ADD COLUMN confirmed_at DATETIME NULL,
  ADD COLUMN risk_confirmed_by INT NULL,
  ADD COLUMN risk_confirmed_at DATETIME NULL;

CREATE TABLE device_write_lock (
  device_id INT NOT NULL PRIMARY KEY,
  task_id INT NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_device_write_lock_device FOREIGN KEY (device_id) REFERENCES device(id),
  CONSTRAINT fk_device_write_lock_task FOREIGN KEY (task_id) REFERENCES deploy_task(id)
);
