package id.ropi.pos2

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CashierDiagnosticDispatchTest {
    @Test fun requiresExactOriginAndEndpoint() {
        val site = "https://pos2.example"
        assertTrue(canDispatchDiagnostic(site, site, "POST", DIAGNOSTIC_PATH))
        assertFalse(canDispatchDiagnostic(site, "https://other.example", "POST", DIAGNOSTIC_PATH))
        assertFalse(canDispatchDiagnostic(null, site, "POST", DIAGNOSTIC_PATH))
        assertFalse(canDispatchDiagnostic(site, site, "GET", DIAGNOSTIC_PATH))
        assertFalse(canDispatchDiagnostic(site, site, "POST", "$DIAGNOSTIC_PATH?redirect=1"))
    }
}
