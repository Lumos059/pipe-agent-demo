package com.wcp.auth;

import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.Test;
import org.springframework.boot.DefaultApplicationArguments;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;

class AuthSchemaMigrationTest {

    @Test
    void addsAuthVersionToExistingUserTableAndCanRunAgain() throws Exception {
        JdbcDataSource source = new JdbcDataSource();
        source.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        JdbcTemplate jdbc = new JdbcTemplate(source);
        jdbc.execute("CREATE TABLE sys_user(id BIGINT PRIMARY KEY, name VARCHAR(64))");
        jdbc.update("INSERT INTO sys_user(id, name) VALUES (1, '成员')");

        AuthSchemaMigration migration = new AuthSchemaMigration(source);
        migration.run(new DefaultApplicationArguments(new String[0]));
        migration.run(new DefaultApplicationArguments(new String[0]));

        Integer version = jdbc.queryForObject("SELECT auth_version FROM sys_user", Integer.class);
        assertEquals(0, version);
    }
}
