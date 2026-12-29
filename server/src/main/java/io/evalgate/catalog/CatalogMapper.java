package io.evalgate.catalog;

import java.util.List;
import java.util.Map;
import org.apache.ibatis.annotations.*;
import io.evalgate.common.Page.Window;
import io.evalgate.catalog.Catalog.*;

@Mapper
interface CatalogMapper {
    @Select("SELECT LAST_INSERT_ID()")
    String lastId();

    @Select("SELECT adapter_key FROM project WHERE id=#{id}")
    String adapter(long id);

    record Frozen(String label,String targetRef,String config,String fingerprint) {}

    @Select("SELECT label,target_ref,config_snapshot,fingerprint FROM app_version WHERE id=#{id}")
    Frozen frozen(long id);

    @Insert("INSERT INTO project(code,name,adapter_key) VALUES(#{code},#{name},#{adapterKey})")
    void insertProject(Project value);

    @Select("SELECT id FROM project WHERE id=#{id}")
    Long project(long id);

    @Insert("""
        INSERT INTO app_version(project_id,label,target_ref,config_snapshot,fingerprint)
        VALUES(#{project},#{v.label},#{v.targetRef},#{config},#{hash})
        """)
    void insertVersion(long project, Version v, String config, String hash);

    record Published(String id, String hash, String rules) {}

    @Select("""
        SELECT CAST(id AS CHAR),dataset_hash,rules_version FROM suite_version
        WHERE project_id=#{project} AND suite_key=#{key} AND revision=#{revision}
        """)
    Published published(long project, String key, int revision);

    @Insert("""
        INSERT INTO suite_version(project_id,suite_key,revision,dataset_hash,rules_version)
        VALUES(#{project},#{s.suiteKey},#{s.revision},#{hash},#{s.rulesVersion})
        """)
    void insertSuite(long project, Suite s, String hash);

    @Insert("""
        INSERT INTO case_item(suite_version_id,case_key,input_json,expected_json,severity,fixture_ref,replay_policy)
        VALUES(#{suite},#{c.caseKey},#{input},#{expected},#{c.severity},#{c.fixtureRef},#{c.replayPolicy})
        """)
    void insertCase(String suite, Scenario c, String input, String expected);

    @Select("SELECT COUNT(*) FROM app_version WHERE project_id=#{project} AND id IN (#{baseline},#{candidate})")
    int versionsInProject(long project, long baseline, long candidate);

    @Select("""
        SELECT c.id FROM case_item c JOIN suite_version s ON c.suite_version_id=s.id
        WHERE s.project_id=#{project} AND s.id=#{suite} ORDER BY c.id
        """)
    List<Long> caseIds(long project, long suite);

    @Select("""
        SELECT CAST(id AS CHAR) id, code, name, adapter_key adapterKey
        FROM project WHERE id>#{cursor} ORDER BY project.id LIMIT #{fetch}
        """)
    List<Map<String,Object>> projects(Window w);

    @Select("""
        SELECT CAST(id AS CHAR) id,label,target_ref targetRef,config_snapshot configSnapshot,fingerprint
        FROM app_version WHERE project_id=#{project} AND id>#{w.cursor} ORDER BY app_version.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> versions(long project, Window w);

    @Select("""
        SELECT CAST(s.id AS CHAR) id,suite_key suiteKey,revision,dataset_hash datasetHash,rules_version rulesVersion,
               (SELECT COUNT(*) FROM case_item WHERE suite_version_id=s.id) caseCount
        FROM suite_version s WHERE project_id=#{project} AND s.id>#{w.cursor} ORDER BY s.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> suites(long project, Window w);

    @Select("""
        SELECT CAST(c.id AS CHAR) id,case_key caseKey,input_json AS input,expected_json expected,
               severity,fixture_ref fixtureRef,replay_policy replayPolicy
        FROM case_item c JOIN suite_version s ON s.id=c.suite_version_id
        WHERE s.project_id=#{project} AND s.id=#{suite} AND c.id>#{w.cursor} ORDER BY c.id LIMIT #{w.fetch}
        """)
    List<Map<String,Object>> cases(long project, long suite, Window w);
}
