package io.evalgate.catalog;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.util.*;

import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import io.evalgate.catalog.Catalog.Scenario;
import io.evalgate.common.Json;
import io.evalgate.common.Problem;

@Component
record JsonLines(Json json) {
    private static final JsonMapper STRICT = JsonMapper.builder()
            .enable(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY, DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .build();

    record Issue(int line, String message) {}
    record Preview(List<Scenario> cases, List<Issue> errors, String datasetHash) {}

    Preview parse(byte[] file, String rulesVersion) {
        boolean rag = Rag.VERSION.equals(rulesVersion);
        boolean trajectory = Trajectory.VERSION.equals(rulesVersion);
        boolean metrics = Metrics.VERSION.equals(rulesVersion);
        if (!rag && !trajectory && !metrics && !"equals-v1".equals(rulesVersion)) throw Problem.invalid();
        var cases = new ArrayList<Scenario>();
        var errors = new ArrayList<Issue>();
        var seen = new HashMap<String,Integer>();
        if (file == null || file.length == 0) errors.add(new Issue(1, "文件为空"));
        // Split bytes before strict decoding so even malformed UTF-8 has a physical line number.
        int line = 0;
        for (int start = 0; file != null && start < file.length;) {
            if (++line > 500) {
                errors.add(new Issue(line, "超过 500 条上限，停止读取"));
                break;
            }
            int end = start;
            while (end < file.length && file[end] != '\n') end++;
            try {
                String text = StandardCharsets.UTF_8.newDecoder()
                        .decode(ByteBuffer.wrap(file, start, end - start)).toString();
                if (line == 1 && text.startsWith("\uFEFF")) text = text.substring(1);
                if (text.isBlank()) throw invalid("空行，请删除或填写用例");
                Scenario row = scenario(STRICT.readTree(text), metrics, trajectory, rag);
                Integer first = seen.putIfAbsent(row.caseKey(), line);
                if (first != null) throw invalid("caseKey 与第 " + first + " 行重复");
                cases.add(row);
            } catch (CharacterCodingException ex) {
                errors.add(new Issue(line, "无效 UTF-8 编码"));
            } catch (JacksonException ex) {
                errors.add(new Issue(line, "JSON 语法错误、字段重复或一行多个值"));
            } catch (Problem ex) {
                errors.add(new Issue(line, ex.getMessage()));
            }
            start = end + 1;
        }
        return errors.isEmpty() ? new Preview(cases, errors, json.hash(cases))
                : new Preview(List.of(), errors, null);
    }

    private static Scenario scenario(JsonNode row, boolean metrics, boolean trajectory, boolean rag) {
        if (!row.isObject() || row.size() != 4 || !row.has("caseKey") || !row.has("severity")
                || !row.has("input") || !row.has("expected"))
            throw invalid("每行只含 caseKey、severity、input 和 expected");
        var key = row.get("caseKey");
        if (!key.isString() || !key.asString().matches(Catalog.KEY) || Json.sensitive(key.asString()))
            throw invalid("caseKey 格式不合法或含敏感标识");
        var severity = row.get("severity");
        if (!severity.isString() || !severity.asString().matches("CRITICAL|NORMAL"))
            throw invalid("severity 只能为 CRITICAL 或 NORMAL");
        if (metrics || trajectory || rag) {
            if (!row.get("input").isObject() || !row.get("expected").isObject()) throw invalid("输入与指标应为对象");
            Map<String,Object> input = STRICT.convertValue(row.get("input"), new TypeReference<>() {});
            Map<String,Object> rules = STRICT.convertValue(row.get("expected"), new TypeReference<>() {});
            try {
                if (rag) Rag.validate(input,rules);
                else if (trajectory) Trajectory.validate(input, rules);
                else Metrics.validate(input, rules);
            } catch (Problem ex) {
                if (rag) throw invalid("请检查两侧排名、相关文档、K 与存档深度或语义字段");
                if (trajectory) throw invalid("请检查目标、工具唯一性、参数、无环依赖及写入预期");
                throw invalid("请检查脱敏文本、字段上限、指标版本、结构类型与非负整数容差");
            }
            return new Scenario(key.asString(),input,rules,severity.asString(),"none","NEVER");
        }
        return new Scenario(key.asString(), fields(row, "input"), fields(row, "expected"),
                severity.asString(), "none", "NEVER");
    }

    private static Map<String,Object> fields(JsonNode row, String name) {
        var node = row.get(name);
        if (!node.isObject()) throw invalid(name + " 应为对象");
        Map<String,Object> fields = STRICT.convertValue(node, new TypeReference<>() {});
        if (fields.keySet().stream().anyMatch(Json::sensitive)) throw invalid(name + " 含敏感字段");
        try {
            Targets.fields(fields);
        } catch (Problem ex) {
            throw invalid(name + " 需含 1–32 个合法字段，值限 32 位整数或布尔值");
        }
        return fields;
    }

    private static Problem invalid(String message) {
        return new Problem(422, "INVALID_LINE", message);
    }
}
