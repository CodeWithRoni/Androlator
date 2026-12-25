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
#include <QStorageInfo>
#include "src/input/controls.hpp"
#include <QLockFile>
#include <memory>

class Bridge final : public QObject {
    Q_OBJECT
    QProcess worker;
    QTimer timer, polling, pad;
    std::unique_ptr<QLockFile> guard;
    bool pending=false;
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
        connect(&pad,&QTimer::timeout,this,[this]{
            int key=controls::nextKey();
            if(key && QGuiApplication::applicationState()==Qt::ApplicationActive) emit button(key);
        });
        if(!smoke) pad.start(60);
        connect(&polling,&QTimer::timeout,this,[this]{
            if(!pending && worker.state()==QProcess::Running) send({{"op","list"}});
        });
        connect(&timer,&QTimer::timeout,this,&Bridge::sample);
        sample();
        timer.start(1500);
        connect(&worker,&QProcess::started,this,[this]{send({{"op","list"},{"catalog",true}});});
        connect(&worker,&QProcess::errorOccurred,this,[this]{emit problem("Profile service unavailable. Check androlatord.exe.");});
        connect(&worker,&QProcess::finished,this,[this]{emit problem("Profile service stopped. Restart Androlator.");});
        connect(&worker,&QProcess::readyReadStandardOutput,this,[this]{
            while(worker.canReadLine()) {
                pending=false;
                auto data=QJsonDocument::fromJson(worker.readLine()).toVariant().toMap();
                if(data.contains("catalog")){emit catalog(data["catalog"].toMap());}
                if(data.contains("progress")){emit step(data["progress"].toString());pending=true;continue;}
                if(data.contains("update")){emit releaseInfo(data);continue;}
                if(!data.contains("profiles")) {
                    emit problem(data.value("error","Invalid profile response").toString());
                    continue;
                }
                emit profiles(data);
                received=true;
            }
        });
        auto dir=QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
        if(!smoke && !QDir().mkpath(dir)) { emit problem("Cannot create profile storage"); return; }
        if(!smoke){
            guard=std::make_unique<QLockFile>(dir+"/desktop.lock");
            guard->setStaleLockTime(0);
            if(!guard->tryLock()){emit problem("Another Androlator window is open.");return;}
        }
        worker.start(QCoreApplication::applicationDirPath()+"/androlatord.exe",
                     QStringList{smoke?QStringLiteral(":memory:"):dir+"/profiles.db"});
        if(smoke) {
            QTimer::singleShot(3500,this,[this]{QCoreApplication::exit(received?0:3);});
            return;
        }
        polling.start(2000);
    }
    Q_INVOKABLE bool hypervisor() const {return controls::accelerated();}
    Q_INVOKABLE double freeSpace() const {
        return QStorageInfo(QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation)).bytesAvailable();
    }
    Q_INVOKABLE void install(int uid,const QUrl &url){
        if(url.isLocalFile())send({{"op","install"},{"id",uid},{"file",url.toLocalFile()}});
    }
    Q_INVOKABLE void send(QVariantMap req) {
        if(worker.state()!=QProcess::Running) {emit problem("Profile service offline");return;}
        pending=true;
        req["v"]=1;
        worker.write(QJsonDocument::fromVariant(req).toJson(QJsonDocument::Compact)+'\n');
    }
signals:
    void catalog(QVariantMap info);
    void step(QString text);
    void releaseInfo(QVariantMap result);
    void stats(int cpu,double used,double total);
    void profiles(QVariantMap data);
    void problem(QString message);
    void button(int key);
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
