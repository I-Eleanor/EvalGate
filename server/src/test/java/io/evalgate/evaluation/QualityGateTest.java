package io.evalgate.evaluation;

import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

import static io.evalgate.evaluation.QualityGate.*;
import static org.junit.jupiter.api.Assertions.*;

class QualityGateTest {
    private final Side base = new Side(1,"BUSINESS_FAIL","7",null,
            Map.of("new",true,"old",false,"fixed",false));
    private final Side candidate = new Side(2,"BUSINESS_FAIL","9",null,
            Map.of("old",false,"fixed",true,"new",false));

    @Test
    void replayCannotPassOrMaskRegression() {
        var ok = new Side(1,"PASS","7",null,Map.of("tag",true));
        var fail = new Side(2,"BUSINESS_FAIL","8",null,Map.of("tag",false));
        assertEquals(Set.of("ARCHIVE_REPLAY"),compare(ok,ok,true,"STUDY_REPLAY").reasons());
        assertEquals(Set.of("NEW_CRITICAL_FAILURE","ARCHIVE_REPLAY"),
                compare(ok,fail,true,"STUDY_REPLAY").reasons());
    }

    @Test
    void changedFailuresAreNotCancelledByFixes() {
        var result = compare(base,candidate,true,"HTTP_DEPLOYMENT");
        assertEquals("REGRESSED",result.change());
        assertEquals(List.of("new"),result.regressed());
        assertEquals(List.of("old"),result.persistent());
        assertEquals(List.of("fixed"),result.recovered());
        assertEquals(Set.of("NEW_CRITICAL_FAILURE","PERSISTING_CRITICAL_FAILURE"),result.reasons());
        var normal = compare(base,candidate,false,"HTTP_DEPLOYMENT");
        assertEquals("REGRESSED",normal.change());
        assertTrue(normal.reasons().isEmpty());
    }

    @Test
    void onlyVerifiedComparableFailuresCanBlock() {
        for (var invalid : List.of(
                new Side(2,"BUSINESS_FAIL","9",null,Map.of("new",false)),
                new Side(2,"PASS","9",null,candidate.rules()),
                new Side(2,"BUSINESS_FAIL",null,null,candidate.rules()))) {
            var result = compare(base,invalid,true,"FIXTURE_LABEL");
            assertEquals("INCOMPARABLE",result.change());
            assertEquals(Set.of("INSUFFICIENT_EVIDENCE"),result.reasons());
            assertTrue(result.regressed().isEmpty());
        }
        var mismatch = compare(base,candidate,true,"ENVIRONMENT_MISMATCH");
        assertEquals("INCOMPARABLE",mismatch.change());
        assertEquals(Set.of("ENVIRONMENT_MISMATCH"),mismatch.reasons());
    }
}
