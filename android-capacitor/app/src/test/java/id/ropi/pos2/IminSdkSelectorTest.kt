package id.ropi.pos2

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class IminSdkSelectorTest {
    @Test fun selectsTheMatchingFamilyForOutletHardware() {
        assertEquals(IminSdk.V1, selectIminSdk("iMin", "D1", 30))
        assertEquals(IminSdk.V1, selectIminSdk("iMin", "M2-Max", 30))
        assertEquals(IminSdk.V2, selectIminSdk("iMin Technology", "I23M01", 33))
    }

    @Test fun doesNotInferSupportFromAndroidVersionAlone() {
        assertNull(selectIminSdk("iMin", "I23M01", 31))
        assertNull(selectIminSdk("Other", "I23M01", 33))
        assertNull(selectIminSdk("iMin", "Unknown", 30))
    }
}
