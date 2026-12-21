package id.ropi.pos2

internal enum class IminSdk { V1, V2 }

internal fun selectIminSdk(manufacturer: String, model: String, api: Int): IminSdk? {
    if (!manufacturer.equals("iMin", true) && !manufacturer.equals("iMin Technology", true)) return null
    return when {
        api in 24..30 && model.uppercase(java.util.Locale.ROOT).replace('_', '-') in setOf("D1", "M2-MAX") -> IminSdk.V1
        api == 33 && model.equals("I23M01", true) -> IminSdk.V2
        else -> null
    }
}
