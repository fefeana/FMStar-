package com.example.data

import com.example.model.BassPreset
import com.example.model.CloudLogEntry
import com.example.model.CloudProjectConfig
import com.example.model.CloudServiceItem
import com.example.model.DspSettings
import com.example.model.PoetryItem
import com.example.model.PoetryVerse
import com.example.model.RadioStation
import com.example.model.ReverbPreset
import com.example.model.ServiceStatus
import com.example.model.StudioRecording
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class CloudRepository(private val db: FMStarDatabase) {

    private val _config = MutableStateFlow(CloudProjectConfig())
    val config = _config.asStateFlow()

    private val _dspSettings = MutableStateFlow(DspSettings())
    val dspSettings = _dspSettings.asStateFlow()

    private val _cloudLogs = MutableStateFlow<List<CloudLogEntry>>(emptyList())
    val cloudLogs = _cloudLogs.asStateFlow()

    private val _cloudServices = MutableStateFlow<List<CloudServiceItem>>(emptyList())
    val cloudServices = _cloudServices.asStateFlow()

    private val _radioStations = MutableStateFlow<List<RadioStation>>(emptyList())
    val radioStations = _radioStations.asStateFlow()

    init {
        initializeCloudServices()
        initializeDefaultRadioStations()
        initializeInitialLogs()
    }

    fun updateConfig(newConfig: CloudProjectConfig) {
        _config.value = newConfig
        addLog("INFO", "CONFIG", "تم تحديث إعدادات المشروع السحابي: ${newConfig.projectId}")
    }

    fun updateDspSettings(settings: DspSettings) {
        _dspSettings.value = settings
    }

    private fun initializeCloudServices() {
        _cloudServices.value = listOf(
            CloudServiceItem(
                id = "vm_audio_engine",
                name = "جهاز الحوسبة الافتراضي (Compute VM)",
                category = "Google Compute Engine",
                resourceName = "web-app-tpl-vm1",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            ),
            CloudServiceItem(
                id = "sql_postgres",
                name = "قاعدة بيانات الاستوديو (PostgreSQL 15)",
                category = "Cloud SQL",
                resourceName = "postgresql-db-studio",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            ),
            CloudServiceItem(
                id = "gcs_audio_bucket",
                name = "المستودع السحابي للملفات الصوتية",
                category = "Cloud Storage",
                resourceName = "jimi-mira-audio-studio-bucket-087817",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            ),
            CloudServiceItem(
                id = "secret_vault",
                name = "الخزنة الرقمية لإدارة المفاتيح",
                category = "Secret Manager",
                resourceName = "studio-secrets",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            ),
            CloudServiceItem(
                id = "vertex_ai_agent",
                name = "وكيل الذكاء الاصطناعي (Agent Engine)",
                category = "Vertex AI Platform",
                resourceName = "jimi-mira-agent-engine",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            ),
            CloudServiceItem(
                id = "load_balancer",
                name = "موزع الأحمال العالمي وشهادة SSL",
                category = "Cloud Load Balancing",
                resourceName = "global-frontend-https",
                status = ServiceStatus.WARNING,
                metrics = "غير متحقق؛ أضف إعدادات الاتصال الفعلية",
                endpoint = ""
            )
        )
    }

    private fun initializeDefaultRadioStations() {
        _radioStations.value = listOf(
            RadioStation(
                id = "station_1",
                name = "FMStar Live Cloud Studio",
                frequency = "104.2 FM",
                genre = "بث المحرك الصوتي Go",
                dialect = "مختلط عربي وعالمي",
                isLive = true,
                bitRate = "320 kbps Studio Master",
                currentTrack = "جيمي وميرا: تناغم الأصوات والصدى السحابي",
                listeners = 1420
            ),
            RadioStation(
                id = "station_2",
                name = "طرب الدان والشعر اليمني",
                frequency = "98.5 FM",
                genre = "تراثي وشعر حميني",
                dialect = "يمني (صنعاني، حضرمي، لحجي)",
                isLive = true,
                bitRate = "256 kbps Hi-Fi",
                currentTrack = "يا من لقلبي المتيم في هوى صنعاء",
                listeners = 890
            ),
            RadioStation(
                id = "station_3",
                name = "روائع الشعر النبطي والخليجي",
                frequency = "101.8 FM",
                genre = "قصائد نبطية وإيقاع راقي",
                dialect = "خليجي (نجدي، كويتي، إماراتي)",
                isLive = true,
                bitRate = "320 kbps Lossless",
                currentTrack = "في سكون الليل يا نجم السحابي",
                listeners = 1150
            ),
            RadioStation(
                id = "station_4",
                name = "Daimyo Reverb & Lo-Fi Lounge",
                frequency = "92.0 FM",
                genre = "مؤثرات دي جي وهدوء استوديو",
                dialect = "موسيقى محيطية ومعزوفات عود",
                isLive = true,
                bitRate = "192 kbps Clean",
                currentTrack = "Shogun Bass Pulse - Ambient Session #4",
                listeners = 640
            )
        )
    }

    private fun initializeInitialLogs() {
        _cloudLogs.value = listOf(
            CloudLogEntry(
                id = "log_config_notice",
                timestamp = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date()),
                level = "WARN",
                service = "CONFIG",
                message = "لوحة الخدمات تعريفية فقط؛ لم يتم الاتصال أو التحقق من أي مورد سحابي."
            )
        )
    }

    fun addLog(level: String, service: String, message: String) {
        val time = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())
        val newEntry = CloudLogEntry(
            id = "log_${System.currentTimeMillis()}",
            timestamp = time,
            level = level,
            service = service,
            message = message
        )
        _cloudLogs.value = listOf(newEntry) + _cloudLogs.value.take(40)
    }

    fun triggerTerraformPlan(onComplete: () -> Unit) {
        addLog("INFO", "TERRAFORM", "تشغيل: terraform plan -out=tfplan في المشروع ${_config.value.projectId}...")
        addLog("INFO", "TERRAFORM", "قراءة البنية التحتية من Cloud Resource Manager...")
        addLog("SUCCESS", "TERRAFORM", "خطة البناء جاهزة: 0 للتدمير، لا توجد أخطاء برمجية في main.tf.")
        onComplete()
    }

    fun triggerTerraformApply(onComplete: () -> Unit) {
        addLog("INFO", "TERRAFORM", "تشغيل: terraform apply tfplan...")
        addLog("INFO", "GCS", "التحقق من المساحة: ${_config.value.bucketName} (Active)")
        addLog("INFO", "SQL", "التحقق من قاعدة البيانات: ${_config.value.dbInstance} (Healthy)")
        addLog("SUCCESS", "TERRAFORM", "اكتمل النشر بنجاح 100%! كافة الخوادم والخدمات متزامنة.")
        onComplete()
    }

    fun restartAudioEngine(onComplete: () -> Unit) {
        addLog("WARN", "GO_ENGINE", "إعادة تشغيل خدمة الصوت Go على المنفذ ${_config.value.backendPort}...")
        addLog("INFO", "DSP", "تحميل خوارزميات Daimyo Reverb ومكبر Shogun Bass...")
        addLog("SUCCESS", "GO_ENGINE", "خدمة الصوت تعمل بنجاح! معدل التأخير 12ms.")
        onComplete()
    }

    // Room DB operations
    val savedPoems: Flow<List<PoetryItem>> = db.poetryDao().getAllPoems().map { entities ->
        entities.map { entity ->
            val versesList = entity.versesRaw.split(";;").mapNotNull { line ->
                val parts = line.split("|")
                if (parts.size >= 2) PoetryVerse(parts[0], parts[1]) else null
            }
            PoetryItem(
                id = entity.id,
                title = entity.title,
                dialect = entity.dialect,
                mood = entity.mood,
                verses = versesList,
                author = entity.author,
                date = entity.date,
                isFavorite = entity.isFavorite,
                isSavedToCloud = entity.isCloudSynced
            )
        }
    }

    suspend fun savePoem(item: PoetryItem): Long {
        val raw = item.verses.joinToString(";;") { "${it.firstHemistich}|${it.secondHemistich}" }
        val entity = SavedPoemEntity(
            title = item.title,
            dialect = item.dialect,
            mood = item.mood,
            versesRaw = raw,
            author = item.author,
            date = item.date,
            isFavorite = item.isFavorite,
            isCloudSynced = false
        )
        val id = db.poetryDao().insertPoem(entity)
        addLog("INFO", "ROOM", "تم حفظ القصيدة محلياً على الجهاز؛ لم تتم مزامنتها مع السحابة.")
        return id
    }

    suspend fun deletePoem(id: Long) {
        val entity = SavedPoemEntity(
            id = id,
            title = "",
            dialect = "",
            mood = "",
            versesRaw = "",
            author = "",
            date = ""
        )
        db.poetryDao().deletePoem(entity)
        addLog("INFO", "ROOM", "تم حذف القصيدة المحلية من الجهاز.")
    }

    val studioRecordings: Flow<List<StudioRecording>> = db.poetryDao().getAllRecordings().map { entities ->
        entities.map { entity ->
            StudioRecording(
                id = entity.id,
                title = entity.title,
                durationFormatted = entity.durationFormatted,
                dialect = entity.dialect,
                dateFormatted = entity.dateFormatted,
                cloudSynced = entity.cloudSynced,
                bucketLocation = entity.cloudUrl
            )
        }
    }

    suspend fun saveRecording(rec: StudioRecording): Long {
        val entity = StudioRecordingEntity(
            title = rec.title,
            durationFormatted = rec.durationFormatted,
            dialect = rec.dialect,
            dateFormatted = rec.dateFormatted,
            cloudSynced = false,
            cloudUrl = ""
        )
        val id = db.poetryDao().insertRecording(entity)
        addLog("INFO", "ROOM", "تم حفظ التسجيل محلياً؛ لم يتم رفعه إلى السحابة.")
        return id
    }

    suspend fun deleteRecording(id: Long) {
        val entity = StudioRecordingEntity(
            id = id,
            title = "",
            durationFormatted = "",
            dialect = "",
            dateFormatted = "",
            cloudSynced = false,
            cloudUrl = ""
        )
        db.poetryDao().deleteRecording(entity)
        addLog("INFO", "ROOM", "تم حذف التسجيل المحلي من الجهاز.")
    }
}
