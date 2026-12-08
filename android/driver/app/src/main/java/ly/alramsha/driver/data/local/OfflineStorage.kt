package ly.alramsha.driver.data.local

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import kotlinx.coroutines.flow.Flow
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class CipherText(val iv: String, val value: String)

class DeviceCrypto(context: Context) {
    private val preferences = context.getSharedPreferences("driver_device", Context.MODE_PRIVATE)

    val deviceId: String
        get() = preferences.getString("device_id", null) ?: UUID.randomUUID().toString().also {
            preferences.edit().putString("device_id", it).apply()
        }

    fun encryptToken(token: String) {
        val encrypted = encrypt(token, TOKEN_ALIAS)
        preferences.edit()
            .putString("token_iv", encrypted.iv)
            .putString("token_value", encrypted.value)
            .apply()
    }

    fun readToken(): String? {
        val iv = preferences.getString("token_iv", null) ?: return null
        val value = preferences.getString("token_value", null) ?: return null
        return runCatching { decrypt(CipherText(iv, value), TOKEN_ALIAS) }.getOrNull()
    }

    fun clearToken() {
        preferences.edit().remove("token_iv").remove("token_value").apply()
    }

    fun encryptOutbox(payload: String): CipherText = encrypt(payload, OUTBOX_ALIAS)

    fun decryptOutbox(payload: CipherText): String = decrypt(payload, OUTBOX_ALIAS)

    private fun encrypt(value: String, alias: String): CipherText {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, secretKey(alias))
        return CipherText(
            iv = Base64.encodeToString(cipher.iv, Base64.NO_WRAP),
            value = Base64.encodeToString(cipher.doFinal(value.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP),
        )
    }

    private fun decrypt(value: CipherText, alias: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        val iv = Base64.decode(value.iv, Base64.NO_WRAP)
        cipher.init(Cipher.DECRYPT_MODE, secretKey(alias), GCMParameterSpec(128, iv))
        return String(cipher.doFinal(Base64.decode(value.value, Base64.NO_WRAP)), Charsets.UTF_8)
    }

    private fun secretKey(alias: String): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = keyStore.getKey(alias, null) as? SecretKey
        if (existing != null) return existing
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                alias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build(),
        )
        return generator.generateKey()
    }

    companion object {
        private const val TOKEN_ALIAS = "alramsha-driver-token-v1"
        private const val OUTBOX_ALIAS = "alramsha-driver-outbox-v1"
    }
}

@Entity(tableName = "pending_operations")
data class PendingOperation(
    @PrimaryKey(autoGenerate = true) val sequence: Long = 0,
    val eventId: String,
    val userId: String,
    val deviceId: String,
    val clientTime: String,
    val apiPath: String,
    val aggregateId: String?,
    val payloadIv: String,
    val payloadCipherText: String,
    val status: String = STATUS_PENDING,
    val attempts: Int = 0,
    val errorCode: String? = null,
    val responseIv: String? = null,
    val responseCipherText: String? = null,
)

@Entity(tableName = "cached_snapshots")
data class CachedSnapshot(
    @PrimaryKey val cacheKey: String,
    val payloadIv: String,
    val payloadCipherText: String,
    val savedAtEpochMillis: Long,
)

@Dao
interface OfflineDao {
    @Insert
    suspend fun enqueue(operation: PendingOperation): Long

    @Query("SELECT * FROM pending_operations WHERE status = 'pending' ORDER BY sequence ASC")
    suspend fun pendingInOrder(): List<PendingOperation>

    @Query("SELECT * FROM pending_operations ORDER BY sequence DESC LIMIT 100")
    fun observeRecent(): Flow<List<PendingOperation>>

    @Query("SELECT COUNT(*) FROM pending_operations WHERE status = 'pending'")
    fun observePendingCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM pending_operations WHERE status = 'conflict'")
    fun observeConflictCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM pending_operations WHERE aggregateId = :aggregateId AND status IN ('pending', 'conflict', 'auth_required')")
    suspend fun activeOperationsFor(aggregateId: String): Int

    @Query("UPDATE pending_operations SET status = 'synced', responseIv = :iv, responseCipherText = :value, errorCode = NULL WHERE sequence = :sequence")
    suspend fun markSynced(sequence: Long, iv: String?, value: String?)

    @Query("UPDATE pending_operations SET status = 'conflict', attempts = attempts + 1, errorCode = :error WHERE sequence = :sequence")
    suspend fun markConflict(sequence: Long, error: String)

    @Query("UPDATE pending_operations SET status = 'auth_required', errorCode = 'login_required' WHERE sequence = :sequence")
    suspend fun markAuthenticationRequired(sequence: Long)

    @Query("UPDATE pending_operations SET status = 'pending', errorCode = NULL WHERE status = 'auth_required'")
    suspend fun resumeAfterLogin()

    @Query("UPDATE pending_operations SET attempts = attempts + 1 WHERE sequence = :sequence")
    suspend fun incrementAttempts(sequence: Long)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveSnapshot(snapshot: CachedSnapshot)

    @Query("SELECT * FROM cached_snapshots WHERE cacheKey = :key")
    suspend fun snapshot(key: String): CachedSnapshot?

    @Query("DELETE FROM cached_snapshots WHERE cacheKey = :key")
    suspend fun deleteSnapshot(key: String)
}

@Database(entities = [PendingOperation::class, CachedSnapshot::class], version = 1, exportSchema = true)
abstract class DriverDatabase : RoomDatabase() {
    abstract fun offlineDao(): OfflineDao

    companion object {
        fun create(context: Context): DriverDatabase = Room.databaseBuilder(
            context,
            DriverDatabase::class.java,
            "alramsha-driver.db",
        ).build()
    }
}

fun UUID.asJsonId(): String = toString()

private const val STATUS_PENDING = "pending"
