package id.ropi.pos2

/**
 * Standard base64 without the Android framework, so the cookie codec is
 * exercised by a plain JVM unit test and behaves identically on API 24.
 */
internal object Base64Text {
    private const val ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    private val reverse = IntArray(128) { -1 }.apply {
        ALPHABET.forEachIndexed { index, char -> this[char.code] = index }
    }

    fun encode(bytes: ByteArray): String {
        val out = StringBuilder((bytes.size + 2) / 3 * 4)
        var index = 0
        while (index + 2 < bytes.size) {
            val chunk = (bytes[index].toInt() and 0xff shl 16) or
                (bytes[index + 1].toInt() and 0xff shl 8) or
                (bytes[index + 2].toInt() and 0xff)
            out.append(ALPHABET[chunk ushr 18 and 63])
                .append(ALPHABET[chunk ushr 12 and 63])
                .append(ALPHABET[chunk ushr 6 and 63])
                .append(ALPHABET[chunk and 63])
            index += 3
        }
        when (bytes.size - index) {
            1 -> {
                val chunk = bytes[index].toInt() and 0xff shl 16
                out.append(ALPHABET[chunk ushr 18 and 63]).append(ALPHABET[chunk ushr 12 and 63]).append("==")
            }
            2 -> {
                val chunk = (bytes[index].toInt() and 0xff shl 16) or (bytes[index + 1].toInt() and 0xff shl 8)
                out.append(ALPHABET[chunk ushr 18 and 63])
                    .append(ALPHABET[chunk ushr 12 and 63])
                    .append(ALPHABET[chunk ushr 6 and 63])
                    .append('=')
            }
        }
        return out.toString()
    }

    fun decode(text: String): ByteArray {
        val clean = text.filterNot { it.isWhitespace() }
        val out = java.io.ByteArrayOutputStream(clean.length / 4 * 3)
        var buffer = 0
        var bits = 0
        for (char in clean) {
            if (char == '=') break
            val value = if (char.code in reverse.indices) reverse[char.code] else -1
            require(value >= 0) { "Base64 tidak valid." }
            buffer = (buffer shl 6) or value
            bits += 6
            if (bits >= 8) {
                bits -= 8
                out.write(buffer ushr bits and 0xff)
            }
        }
        return out.toByteArray()
    }
}
