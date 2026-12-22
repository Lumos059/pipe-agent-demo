package com.wcp.project;

import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.List;

/** Adds project archive fields to databases created before the project profile was expanded. */
@Component
public class ProjectSchemaMigration implements ApplicationRunner {

    private record Column(String name, String definition) {
    }

    private static final List<Column> PROJECT_COLUMNS = List.of(
            new Column("coverage", "VARCHAR(512)"),
            new Column("district", "VARCHAR(128)"),
            new Column("start_date", "DATE"),
            new Column("end_date", "DATE"),
            new Column("org_name", "VARCHAR(255)"),
            new Column("source", "VARCHAR(255)"));

    private final DataSource dataSource;

    public ProjectSchemaMigration(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    @Override
    public void run(ApplicationArguments args) throws SQLException {
        try (Connection connection = dataSource.getConnection()) {
            for (Column column : PROJECT_COLUMNS) {
                if (!columnExists(connection.getMetaData(), connection.getCatalog(), "sys_project", column.name())) {
                    try (var statement = connection.createStatement()) {
                        statement.execute("ALTER TABLE sys_project ADD COLUMN " + column.name() + " "
                                + column.definition());
                    }
                }
            }
        }
    }

    private boolean columnExists(DatabaseMetaData metadata, String catalog, String table, String column)
            throws SQLException {
        try (ResultSet columns = metadata.getColumns(catalog, null, null, null)) {
            while (columns.next()) {
                if (table.equalsIgnoreCase(columns.getString("TABLE_NAME"))
                        && column.equalsIgnoreCase(columns.getString("COLUMN_NAME"))) {
                    return true;
                }
            }
        }
        return false;
    }
}
