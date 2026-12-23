-- 知航（云枢智学项目）MySQL 8.0 初始建表脚本
-- 规范依据：数据库准则.wps
-- 注意：本脚本不使用物理外键；关联校验由应用层负责。
-- 时间统一按 UTC 存储（DATETIME），展示层负责时区转换。
-- 主键统一使用 BIGINT AUTO_INCREMENT。

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE DATABASE IF NOT EXISTS `zhihang`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE `zhihang`;

-- audit_logs
CREATE TABLE audit_logs (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	actor_user_id BIGINT, 
	action VARCHAR(60) NOT NULL, 
	entity_type VARCHAR(40) NOT NULL, 
	entity_id BIGINT, 
	before_json JSON, 
	after_json JSON, 
	request_id VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_audit_actor ON audit_logs (actor_user_id);
CREATE INDEX ix_audit_created ON audit_logs (created_at);
CREATE INDEX ix_audit_entity ON audit_logs (entity_type, entity_id);

-- citation_snapshots
CREATE TABLE citation_snapshots (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	qa_run_id BIGINT, 
	ticket_id BIGINT, 
	document_id BIGINT, 
	doc_title VARCHAR(255) NOT NULL, 
	knowledge_base_id BIGINT, 
	knowledge_base_name VARCHAR(120) NOT NULL, 
	section_title VARCHAR(255) NOT NULL, 
	page INTEGER, 
	snippet TEXT NOT NULL, 
	doc_version VARCHAR(32) NOT NULL, 
	owner_name VARCHAR(80) NOT NULL, 
	doc_status_at_capture VARCHAR(20) NOT NULL, 
	doc_updated_at DATETIME NOT NULL, 
	captured_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_citation_document ON citation_snapshots (document_id);
CREATE INDEX ix_citation_kb ON citation_snapshots (knowledge_base_id);
CREATE INDEX ix_citation_run ON citation_snapshots (qa_run_id);
CREATE INDEX ix_citation_ticket ON citation_snapshots (ticket_id);

-- document_chunks
CREATE TABLE document_chunks (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	document_id BIGINT NOT NULL, 
	section_id BIGINT, 
	chunk_index INTEGER NOT NULL, 
	content TEXT NOT NULL, 
	content_hash VARCHAR(64) NOT NULL, 
	qdrant_point_id VARCHAR(80) NOT NULL, 
	active BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_chunks_document_index UNIQUE (document_id, chunk_index), 
	CONSTRAINT uq_chunks_qdrant_point UNIQUE (qdrant_point_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_chunks_active ON document_chunks (active);
CREATE INDEX ix_chunks_document_id ON document_chunks (document_id);
CREATE INDEX ix_chunks_section_id ON document_chunks (section_id);

-- document_sections
CREATE TABLE document_sections (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	document_id BIGINT NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	page_from INTEGER, 
	page_to INTEGER, 
	order_index INTEGER NOT NULL, 
	content MEDIUMTEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_sections_document_order UNIQUE (document_id, order_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_sections_document_id ON document_sections (document_id);

-- documents
CREATE TABLE documents (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	knowledge_base_id BIGINT NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	source VARCHAR(255) NOT NULL, 
	doc_type VARCHAR(16) NOT NULL, 
	version VARCHAR(32) NOT NULL, 
	file_key VARCHAR(500) NOT NULL, 
	file_hash VARCHAR(64) NOT NULL, 
	size_bytes BIGINT NOT NULL, 
	page_count INTEGER, 
	owner_user_id BIGINT NOT NULL, 
	created_by_user_id BIGINT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	error_message TEXT, 
	indexed_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_documents_kb_hash UNIQUE (knowledge_base_id, file_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_documents_created_by_user ON documents (created_by_user_id);
CREATE INDEX ix_documents_kb_status ON documents (knowledge_base_id, status);
CREATE INDEX ix_documents_owner_user ON documents (owner_user_id);
CREATE INDEX ix_documents_status ON documents (status);
CREATE INDEX ix_documents_updated_at ON documents (updated_at);

-- feedbacks
CREATE TABLE feedbacks (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	qa_run_id BIGINT NOT NULL, 
	rating VARCHAR(8) NOT NULL, 
	reason VARCHAR(120) NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_feedbacks_user_run UNIQUE (user_id, qa_run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_feedbacks_created ON feedbacks (created_at);
CREATE INDEX ix_feedbacks_qa_run ON feedbacks (qa_run_id);
CREATE INDEX ix_feedbacks_rating ON feedbacks (rating);

-- knowledge_base_members
CREATE TABLE knowledge_base_members (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	knowledge_base_id BIGINT NOT NULL, 
	user_id BIGINT NOT NULL, 
	is_admin BOOL NOT NULL, 
	joined_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_kb_members_kb_user UNIQUE (knowledge_base_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_kb_members_kb_id ON knowledge_base_members (knowledge_base_id);
CREATE INDEX ix_kb_members_user_id ON knowledge_base_members (user_id);

-- knowledge_bases
CREATE TABLE knowledge_bases (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	name VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	color VARCHAR(16) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_by_user_id BIGINT NOT NULL, 
	deleted_by_user_id BIGINT, 
	deleted_at DATETIME, 
	purge_at DATETIME, 
	version_epoch INTEGER NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_knowledge_bases_name UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_knowledge_bases_created_by ON knowledge_bases (created_by_user_id);
CREATE INDEX ix_knowledge_bases_deleted_by ON knowledge_bases (deleted_by_user_id);
CREATE INDEX ix_knowledge_bases_status ON knowledge_bases (status);

-- notifications
CREATE TABLE notifications (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	ticket_id BIGINT, 
	event_type VARCHAR(40) NOT NULL, 
	read_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_notifications_ticket ON notifications (ticket_id);
CREATE INDEX ix_notifications_user_read ON notifications (user_id, read_at);

-- processing_jobs
CREATE TABLE processing_jobs (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	document_id BIGINT NOT NULL, 
	task_id VARCHAR(80), 
	status VARCHAR(20) NOT NULL, 
	step VARCHAR(40) NOT NULL, 
	attempt INTEGER NOT NULL, 
	error TEXT, 
	started_at DATETIME, 
	finished_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_jobs_document_status ON processing_jobs (document_id, status);
CREATE INDEX ix_jobs_task_id ON processing_jobs (task_id);

-- qa_clarifications
CREATE TABLE qa_clarifications (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	request_id VARCHAR(64) NOT NULL, 
	user_id BIGINT NOT NULL, 
	thread_id BIGINT, 
	question TEXT NOT NULL, 
	clarify_question TEXT NOT NULL, 
	options_json JSON, 
	status VARCHAR(20) NOT NULL, 
	answer_text TEXT, 
	expires_at DATETIME NOT NULL, 
	answered_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_qa_clarifications_request UNIQUE (request_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_qa_clarifications_user_status ON qa_clarifications (user_id, status);
CREATE INDEX ix_qa_clarifications_thread ON qa_clarifications (thread_id);

-- qa_messages
CREATE TABLE qa_messages (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	thread_id BIGINT NOT NULL, 
	message_role VARCHAR(16) NOT NULL, 
	message_type VARCHAR(24) NOT NULL, 
	content TEXT NOT NULL, 
	payload_json JSON, 
	request_id VARCHAR(64), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_qa_messages_request ON qa_messages (request_id);
CREATE INDEX ix_qa_messages_thread_created ON qa_messages (thread_id, created_at);

-- qa_runs
CREATE TABLE qa_runs (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	request_id VARCHAR(64) NOT NULL, 
	user_id BIGINT NOT NULL, 
	thread_id BIGINT, 
	question TEXT NOT NULL, 
	clarification TEXT NOT NULL, 
	context_question TEXT NOT NULL, 
	classification VARCHAR(40), 
	outcome VARCHAR(32) NOT NULL, 
	answer_text TEXT NOT NULL, 
	answer_payload_json JSON, 
	workflow_json JSON, 
	latency_ms INTEGER, 
	model VARCHAR(120), 
	token_usage_json JSON, 
	hidden_at DATETIME, 
	hidden_reason VARCHAR(32), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_qa_runs_request_id UNIQUE (request_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_qa_runs_thread_created ON qa_runs (thread_id, created_at);
CREATE INDEX ix_qa_runs_user_created ON qa_runs (user_id, created_at);

-- qa_threads
CREATE TABLE qa_threads (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	title VARCHAR(80) NOT NULL, 
	pinned BOOL NOT NULL, 
	last_message_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_qa_threads_user_updated ON qa_threads (user_id, updated_at);

-- ticket_attachments
CREATE TABLE ticket_attachments (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	ticket_id BIGINT NOT NULL, 
	ticket_message_id BIGINT, 
	uploader_user_id BIGINT NOT NULL, 
	file_name VARCHAR(255) NOT NULL, 
	file_size_bytes BIGINT, 
	content_type VARCHAR(120), 
	file_key VARCHAR(500), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_ticket_attachments_message ON ticket_attachments (ticket_message_id);
CREATE INDEX ix_ticket_attachments_ticket ON ticket_attachments (ticket_id);
CREATE INDEX ix_ticket_attachments_uploader ON ticket_attachments (uploader_user_id);

-- ticket_messages
CREATE TABLE ticket_messages (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	ticket_id BIGINT NOT NULL, 
	qa_run_id BIGINT, 
	sender_user_id BIGINT, 
	body TEXT NOT NULL, 
	internal BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_ticket_messages_qa_run ON ticket_messages (qa_run_id);
CREATE INDEX ix_ticket_messages_sender ON ticket_messages (sender_user_id);
CREATE INDEX ix_ticket_messages_ticket_created ON ticket_messages (ticket_id, created_at);

-- tickets
CREATE TABLE tickets (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	subject VARCHAR(255) NOT NULL, 
	question TEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	source VARCHAR(16) NOT NULL, 
	creator_user_id BIGINT NOT NULL, 
	knowledge_base_id BIGINT, 
	knowledge_base_name VARCHAR(120) NOT NULL, 
	qa_run_id BIGINT, 
	reason VARCHAR(80) NOT NULL, 
	scope_text VARCHAR(255) NOT NULL, 
	closed_at DATETIME, 
	cancelled_at DATETIME, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_tickets_creator_status ON tickets (creator_user_id, status);
CREATE INDEX ix_tickets_kb_status ON tickets (knowledge_base_id, status);
CREATE INDEX ix_tickets_qa_run ON tickets (qa_run_id);
CREATE INDEX ix_tickets_updated ON tickets (updated_at);

-- user_roles
-- remember_tokens
CREATE TABLE remember_tokens (
	id BIGINT NOT NULL AUTO_INCREMENT,
	user_id BIGINT NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	user_token_version INTEGER NOT NULL,
	expires_at DATETIME NOT NULL,
	last_used_at DATETIME,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_remember_tokens_hash UNIQUE (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_remember_tokens_user ON remember_tokens (user_id);
CREATE INDEX ix_remember_tokens_expires ON remember_tokens (expires_at);

CREATE TABLE user_roles (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	role_code VARCHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_user_roles_user_role UNIQUE (user_id, role_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_user_roles_user_id ON user_roles (user_id);

-- users
CREATE TABLE users (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	name VARCHAR(80) NOT NULL,
	email VARCHAR(255) NOT NULL,
	phone VARCHAR(20),
	avatar_key VARCHAR(32),
	password_hash VARCHAR(255) NOT NULL,
	token_version INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	disabled_at DATETIME, 
	disabled_by_user_id BIGINT, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id),
	CONSTRAINT uq_users_email UNIQUE (email),
	CONSTRAINT uq_users_phone UNIQUE (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_users_disabled_by ON users (disabled_by_user_id);
CREATE INDEX ix_users_status ON users (status);

