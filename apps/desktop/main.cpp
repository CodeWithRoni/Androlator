#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QProcess>
#include <QTimer>
#include <QDir>
#include <QStandardPaths>
#include <QJsonDocument>
#include <QFileInfo>
#include <QRegularExpression>
#include <QQuickStyle>
#include <QVariant>
#include <QUrl>
#include <windows.h>

class Bridge final : public QObject {
    Q_OBJECT
    QProcess worker, probe;
    QTimer timer;
    QString emulator;
    QStringList devices;
    bool testing = false;
    bool received = false;

    static quint64 ticks(FILETIME t) {
        return (quint64(t.dwHighDateTime)<<32) | t.dwLowDateTime;
    }
    quint64 prevTotal=0, prevIdle=0;
    void sample() {
        FILETIME idle{}, kernel{}, user{};
        MEMORYSTATUSEX mem{};
        mem.dwLength=sizeof(mem);
        if (!GetSystemTimes(&idle,&kernel,&user) || !GlobalMemoryStatusEx(&mem)) return;
        auto total=ticks(kernel)+ticks(user);
        auto delta=total-prevTotal;
        if(prevTotal && delta) emit stats(qBound(0,qRound(100.0*(1.0-double(ticks(idle)-prevIdle)/delta)),100),
            double(mem.ullTotalPhys-mem.ullAvailPhys)/1073741824.,double(mem.ullTotalPhys)/1073741824.);
        prevTotal=total;
        prevIdle=ticks(idle);
    }
public:
    ~Bridge() override {
        worker.disconnect(this);
        worker.closeWriteChannel();
        if(worker.state()!=QProcess::NotRunning && !worker.waitForFinished(1500)) worker.kill();
    }
    void start(bool smoke) {
        testing=smoke;
        connect(&timer,&QTimer::timeout,this,&Bridge::sample);
        sample();
        timer.start(1500);
        connect(&worker,&QProcess::started,this,[this]{send({{"op","list"}});});
        connect(&worker,&QProcess::errorOccurred,this,[this]{emit problem("Profile service unavailable. Check androlatord.exe.");});
        connect(&worker,&QProcess::finished,this,[this]{emit problem("Profile service stopped. Restart Androlator.");});
        connect(&worker,&QProcess::readyReadStandardOutput,this,[this]{
            while(worker.canReadLine()) {
                auto data=QJsonDocument::fromJson(worker.readLine()).toVariant().toMap();
                if(!data.contains("profiles")) {
                    emit problem(data.value("error","Invalid profile response").toString());
                    continue;
                }
                emit profiles(data["profiles"].toList());
                received=true;
            }
        });
        auto dir=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
        if(!smoke && !QDir().mkpath(dir)) { emit problem("Cannot create profile storage"); return; }
        worker.start(QCoreApplication::applicationDirPath()+"/androlatord.exe",
                     QStringList{smoke?QStringLiteral(":memory:"):dir+"/profiles.db"});
        if(smoke) {
            QTimer::singleShot(3500,this,[this]{QCoreApplication::exit(received?0:3);});
            return;
        }
        for(auto root: {qEnvironmentVariable("ANDROID_HOME"),qEnvironmentVariable("ANDROID_SDK_ROOT"),
                        qEnvironmentVariable("LOCALAPPDATA")+"/Android/Sdk"}) {
            if(root.isEmpty() || !QDir::isAbsolutePath(root)) continue;
            auto exe=QDir(root).filePath("emulator/emulator.exe");
            if(QFileInfo(exe).isFile()) {emulator=exe; break;}
        }
        if(emulator.isEmpty()) {emit inventory(QStringList{});return;}
        connect(&probe,&QProcess::finished,this,[this](int code,QProcess::ExitStatus status){
            if(!code && status==QProcess::NormalExit) {
                const QRegularExpression valid("^[A-Za-z0-9_.][A-Za-z0-9_.-]{0,127}$");
                for(auto line:QString::fromUtf8(probe.readAllStandardOutput()).split('\n'))
                    if(valid.match(line.trimmed()).hasMatch()) devices.append(line.trimmed());
            }
            emit inventory(devices);
        });
        connect(&probe,&QProcess::errorOccurred,this,[this]{emit inventory({});});
        probe.start(emulator,QStringList{"-list-avds"});
        QTimer::singleShot(12000,this,[this]{if(probe.state()!=QProcess::NotRunning) probe.kill();});
    }
    Q_INVOKABLE void send(QVariantMap req) {
        if(worker.state()!=QProcess::Running) {emit problem("Profile service offline");return;}
        req["v"]=1;
        worker.write(QJsonDocument::fromVariant(req).toJson(QJsonDocument::Compact)+'\n');
    }
    Q_INVOKABLE bool launch(QString avd,int cores,int ram) {
        if(testing || !devices.contains(avd) || cores<1 || cores>8 || ram<1 || ram>16) return false;
        return QProcess::startDetached(emulator,QStringList{"-avd",avd,"-cores",QString::number(cores),
                                       "-memory",QString::number(ram*1024)});
    }
signals:
    void stats(int cpu,double used,double total);
    void profiles(QVariantList rows);
    void problem(QString message);
    void inventory(QStringList names);
};

int main(int argc,char **argv) {
    QGuiApplication app(argc,argv);
    app.setApplicationName("Androlator");
    QQuickStyle::setStyle("Basic");
    Bridge bridge;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("host",&bridge);
    engine.load(QUrl("qrc:/Main.qml"));
    if(engine.rootObjects().isEmpty()) return 2;
    bridge.start(app.arguments().contains("--smoke"));
    return app.exec();
}
#include "main.moc"
