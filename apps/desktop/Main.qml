import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Native
import "Logic.js" as Logic

ApplicationWindow {
    id: win
    visible: true
    width: 1230
    height: 780
    minimumWidth: 960
    minimumHeight: 690
    title: "Androlator"
    color: "#f5f7fc"
    font.family: "Segoe UI"
    font.pixelSize: 14
    property var records: []
    property var devices: []
    property bool canUpdate:false
    property bool checking:false
    property bool managed: false
    property var catalogData: ({})
    property bool downloading: false
    property string downloadStatus: ""
    property int targetId: 0
    property var live: records.filter(r=>r.active)
    property bool whpx: host.hypervisor()
    onClosing: function(close) {
        if(downloading){close.accepted=false;return}
        if (live.length) {
            close.accepted=false
            exitWarning.open()
        }
    }
    function editProfile(r) {
        chosen=r
        create.open()
    }
    function keypress(code) {
        if(remote.opened && !create.opened) host.send({op:"key",id:targetId,code:code})
    }
    property string group: ""
    property bool grid: false
    property bool overview: true
    property bool online: false
    property string note: ""
    property var cpu: []
    property var memory: []
    property string ramText: "—"
    property var shown: Logic.filtered(records, group, search.text)
    property var chosen: null
    readonly property color blue: "#125bdf"
    readonly property color ink: "#101c35"
    Connections {
        target: host
        function onCatalog(info) {
            win.catalogData=info
            if(info.revision) setup.open()
        }
        function onStep(text) { win.downloadStatus=text }
        function onProfiles(data) {
            if(data.op==="refresh" && win.downloading){
                win.downloading=false
                win.downloadStatus=data.managed ? "Ready. Close this window and choose New instance." : "Runtime incomplete."
            }
            if(JSON.stringify(win.records)!==JSON.stringify(data.profiles)) win.records=data.profiles
            if(JSON.stringify(win.devices)!==JSON.stringify(data.devices)) win.devices=data.devices
            win.managed=data.managed
            win.online=true
            if(data.op==="add" || data.op==="edit") {
                create.close()
                search.clear()
                win.group=""
            }
            if(data.op!=="list") win.note=""
            if(remote.opened && !win.live.some(r=>r.uid===win.targetId && r.state==="Running")) remote.close()
        }
        function onButton(key) { win.keypress(key) }
        function onReleaseInfo(result) {
            win.checking=false
            win.note=result.update
            win.canUpdate=!!result.canInstall
        }
        function onProblem(message) {
            if(win.downloading){win.downloading=false;win.downloadStatus=message;return}
            win.checking=false
            if (create.opened) issue.text = message
            else win.note = message
        }
        function onStats(pct, used, total) {
            win.cpu = Logic.history(win.cpu,pct)
            win.memory = Logic.history(win.memory,100*used/total)
            win.ramText = used.toFixed(1)+" / "+Math.round(total)+" GB"
        }
    }
    component ActionButton: Button {
        id: action
        property bool primary: false
        implicitHeight: 39
        implicitWidth: Math.max(44,contentItem.implicitWidth+30)
        opacity: enabled ? 1 : 0.5
        background: Rectangle {
            radius: 7
            border.color: action.primary ? win.blue : "#d4ddea"
            color: action.primary ? (action.hovered ? "#0845bd" : win.blue) :
                (action.hovered ? "#edf4ff" : "white")
        }
        contentItem: Text {
            text: action.text
            color: action.primary ? "white" : win.blue
            font.pixelSize: 14
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }
    component Metric: ColumnLayout {
        id: metric
        required property var samples
        required property string heading
        Label { text: metric.heading; color: "#e1efff"; font.pixelSize: 19; font.bold: true }
        Canvas {
            id: plot
            Layout.fillWidth: true
            Layout.preferredHeight: 58
            property var points: metric.samples
            onPointsChanged: requestPaint()
            onPaint: {
                let ctx = getContext("2d")
                ctx.clearRect(0,0,width,height)
                ctx.strokeStyle="#304868"
                ctx.lineWidth=1
                for(let i=1;i<=3;i++){
                    ctx.beginPath()
                    ctx.moveTo(0,height*i/3-1)
                    ctx.lineTo(width,height*i/3-1)
                    ctx.stroke()
                }
                ctx.strokeStyle="#38bfff"
                ctx.lineWidth=2.5
                ctx.beginPath()
                for(let j=0;j<points.length;j++){
                    let x=width*(48-points.length+j)/47
                    let y=2+(height-4)*(1-points[j]/100)
                    if(j===0) ctx.moveTo(x,y)
                    else ctx.lineTo(x,y)
                }
                ctx.stroke()
            }
        }
    }
    Rectangle {
        id: sidebar
        width: win.width < 1080 ? 196 : 234
        height: parent.height
        color: "#0b1730"
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 8
            Label { text: "◢  Androlator"; color: "white"; font.bold: true; font.pixelSize: 22; Layout.bottomMargin: 15; Layout.topMargin: 12 }
            Repeater {
                model: ["Dashboard","Instances","Groups","All instances","Phones","Tablets"]
                delegate: Rectangle {
                    id: nav
                    required property int index
                    required property string modelData
                    property string filter: index === 4 ? "Phone" : index === 5 ? "Tablet" : ""
                    property bool selectedItem: index===0 ? win.overview : index===1 ? !win.overview :
                        index>2 && win.group===filter
                    Layout.fillWidth: true
                    Layout.preferredHeight: 40
                    Layout.topMargin: index===2 ? 8 : 0
                    radius: 8
                    color: selectedItem ? (index<2 ? win.blue : "#1d3151") : pointer.containsMouse && index!==2 ? "#162849" : "transparent"
                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: nav.modelData
                        font.pixelSize: nav.index===2 ? 13 : 16
                        color: nav.index===2 ? "#92a7cb" : "white"
                    }
                    Label {
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        visible: nav.index>2
                        color: "#b7d3ff"
                        text: Logic.filtered(win.records,nav.filter,"").length
                    }
                    MouseArea {
                        id: pointer
                        anchors.fill: parent
                        hoverEnabled: true
                        enabled: nav.index!==2
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if(nav.index<2) win.overview = nav.index===0
                            win.group = nav.filter
                            search.clear()
                        }
                    }
                }
            }
            Item { Layout.fillHeight: true }
            Label { text: win.whpx ? "WHPX detected" : "Check virtualization"; font.bold: true; color: "#92a7cb" }
            Label { text: win.devices.length+" AVDs" + (win.managed ? " + Android 13" : ""); color: "white" }
            ActionButton {
                text: win.checking ? "Checking…" : win.canUpdate ? "Run update" : "Check updates"
                enabled: !win.checking && !win.live.length && win.online
                onClicked: {
                    win.checking=true
                    host.send({op:"update",install:win.canUpdate})
                }
            }
            ActionButton { text: "Runtime setup"; onClicked: setup.open() }
            Label { text: "v0.3.0   /   Draft"; color: "#92a7cb"; Layout.topMargin: 14 }
        }
    }
    ColumnLayout {
        anchors.left: sidebar.right
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.margins: 26
        spacing: 18
        Label { text: win.overview ? "Dashboard" : "Instances"; color: win.ink; font.bold: true; font.pixelSize: 32 }
        Rectangle {
            visible: win.overview
            Layout.fillWidth: true
            Layout.preferredHeight: 164
            radius: 14
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#0a1935" }
                GradientStop { position: 1; color: "#10366c" }
            }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                Label { text: "Host performance    /    "+win.live.length+" active"; color: "white"; font.bold: true; font.pixelSize: 17 }
                RowLayout {
                    spacing: 42
                    Metric { Layout.fillWidth: true; samples: win.cpu; heading: "CPU    "+(win.cpu.length ? win.cpu[win.cpu.length-1]+"%" : "—") }
                    Metric { Layout.fillWidth: true; samples: win.memory; heading: "RAM    "+win.ramText }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Label { text: (win.group || "All")+"  ·  "+win.shown.length; color: win.ink; font.bold: true; font.pixelSize: 20; Layout.fillWidth: true }
            TextField {
                id: search
                Layout.preferredWidth: Math.min(246,win.width*0.19)
                Layout.preferredHeight: 39
                placeholderText: "Search instances"
                leftPadding: 12
                background: Rectangle { color: "white"; radius: 7; border.color: search.activeFocus ? win.blue : "#d4ddea" }
            }
            ActionButton {
                visible: win.live.length>0
                text:"Stop all"
                onClicked: stopAll.open()
            }
            ActionButton { text: "List"; primary: !win.grid; onClicked: win.grid=false }
            ActionButton { text: "Grid"; primary: win.grid; onClicked: win.grid=true }
            ActionButton { text: "+  New instance"; primary: true; enabled: win.online; onClicked: win.editProfile(null) }
        }
        Label {
            visible: text.length>0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: win.note
            color: "#874217"
        }
        Rectangle {
            Layout.fillHeight: true
            Layout.fillWidth: true
            radius: 12
            color: "white"
            border.color: "#dfe6ef"
            Column {
                visible: !win.shown.length
                anchors.centerIn: parent
                spacing: 12
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: !win.online ? "Connecting to profile service…" : win.records.length ? "No matching instances" : "Create your first instance"
                    font.bold: true
                    font.pixelSize: 21
                    color: win.ink
                }
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: win.records.length ? "Try another group or search term." : "Create a managed phone or link an Android virtual device."
                    color: "#566785"
                }
            }
            GridView {
                id: view
                anchors.fill: parent
                anchors.margins: 12
                clip: true
                model: win.shown
                cellWidth: Math.floor(width / (win.grid ? (width>970 ? 3 : 2) : 1))
                cellHeight: win.grid ? 172 : 112
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: tile
                    required property var modelData
                    property bool ready: modelData.available
                    width: view.cellWidth
                    height: view.cellHeight
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 4
                        radius: 9
                        color: "#f8faff"
                        border.color: "#e7edf7"
                        Label {
                            anchors.left: parent.left
                            anchors.leftMargin: 16
                            anchors.top: parent.top
                            anchors.topMargin: 13
                            width: parent.width-(win.grid ? 32 : 308)
                            text: tile.modelData.name
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            color: win.ink
                            font.bold: true
                            font.pixelSize: 18
                        }
                        Label {
                            x: 16
                            y: 43
                            width: parent.width-(win.grid ? 32 : 308)
                            elide: Text.ElideRight
                            color: "#4d6284"
                            text: tile.modelData.kind+"  ·  "+tile.modelData.cores+" cores  ·  "+tile.modelData.ram+" GB  ·  "+(tile.modelData.avd==="@managed" ? "Android 13" : tile.modelData.avd || "Profile only")
                        }
                        Row {
                            anchors.right: parent.right
                            anchors.rightMargin: 14
                            y: win.grid ? 108 : 31
                            spacing: 8
                            ActionButton {
                                text: tile.modelData.active ? "Stop" : "Start"
                                enabled: tile.modelData.active || tile.ready
                                primary: !tile.modelData.active
                                onClicked: host.send({op:tile.modelData.active ? "stop" : "start", id:tile.modelData.uid})
                            }
                            ActionButton {
                                text: tile.modelData.active ? "Controls" : "Edit"
                                enabled: !tile.modelData.active || tile.modelData.state==="Running"
                                onClicked: {
                                    if(tile.modelData.active) {win.targetId=tile.modelData.uid;remote.open()}
                                    else win.editProfile(tile.modelData)
                                }
                            }
                            ActionButton {
                                text: tile.modelData.active ? "APK" : "Remove"
                                enabled: !tile.modelData.active || tile.modelData.state==="Running"
                                onClicked: {
                                    if(tile.modelData.active){win.targetId=tile.modelData.uid;apk.open()}
                                    else {win.chosen=tile.modelData;confirm.open()}
                                }
                            }
                        }
                        Label {
                            x:16; y:68
                            width: parent.width-(win.grid ? 32 : 310)
                            text: tile.modelData.state + (tile.modelData.detail ? " · "+tile.modelData.detail : "")
                            color: tile.modelData.active ? "#087958" : "#775226"
                            elide: Text.ElideRight
                            font.bold:true
                        }
                    }
                }
            }
        }
    }
    Dialog {
        id: create
        anchors.centerIn: parent
        title: win.chosen ? "Edit instance" : "New instance"
        modal: true
        width: 440
        onOpened: {
            issue.text=""
            let r=win.chosen
            profileName.text=r ? r.name : ""
            kind.currentIndex=r && r.kind==="Tablet" ? 1 : 0
            avd.currentIndex=r ? Math.max(0,avd.find(r.avd==="@managed" ? "Managed Android 13" : r.avd)) : (win.managed ? 1 : 0)
            cores.value=r ? r.cores : 2
            ram.value=r ? r.ram : 2
            renderer.currentIndex=r ? renderer.find(r.renderer) : 0
            network.currentIndex=r ? network.find(r.network) : 0
            dns.text=r ? r.dns : ""
            cold.checked=!!r && r.cold
            profileName.forceActiveFocus()
        }
        ColumnLayout {
            width: parent.width
            spacing: 12
            TextField { id: profileName; Layout.fillWidth: true; placeholderText: "Profile name"; maximumLength: 48 }
            ComboBox { id: kind; Layout.fillWidth: true; model: ["Phone","Tablet"] }
            Label { text: "Android virtual device" }
            ComboBox { id: avd; Layout.fillWidth: true; model: ["Profile only"].concat(win.managed || (win.chosen && win.chosen.avd==="@managed") ? ["Managed Android 13"] : []).concat(Array.from(win.devices)).concat(win.chosen && win.chosen.avd && win.chosen.avd!=="@managed" && win.devices.indexOf(win.chosen.avd)<0 ? [win.chosen.avd] : []) }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: avd.currentText==="Managed Android 13" ? "Private storage for this device." : avd.currentIndex>0 ? "Uses existing AVD data." : "Profile only. Install an Android runtime to boot."
                color: "#536582"
            }
            RowLayout {
                Label { text: "Cores" }
                SpinBox { id: cores; from: 1; to: 8; value: 2 }
                Label { text: "RAM (GB)" }
                SpinBox { id: ram; from: 1; to: 16; value: 2 }
            }
            RowLayout {
                ComboBox { id:renderer; model:["auto","host","software","swiftshader","swangle"]; Layout.fillWidth:true }
                ComboBox { id:network; model:["Full","LTE","Edge"]; Layout.fillWidth:true }
            }
            TextField { id:dns; Layout.fillWidth:true; placeholderText:"Optional DNS server (IPv4)" }
            CheckBox { id:cold; text:"Cold boot" }
            Label { id: issue; visible: !!text; color: "#ad3434"; Layout.fillWidth: true; wrapMode: Text.Wrap }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                ActionButton { text: "Cancel"; onClicked: create.close() }
                ActionButton {
                    text: "Save profile"
                    primary: true
                    enabled: profileName.text.trim().length>0
                    onClicked: {
                        let device=avd.currentText==="Managed Android 13" ? "@managed" : avd.currentIndex>0 ? avd.currentText : ""
                        let req=Logic.config(profileName.text,kind.currentText,device,cores.value,ram.value)
                        if(win.chosen){req.id=win.chosen.uid;req.op="edit"}
                        req.dns=dns.text.trim()
                        req.renderer=renderer.currentText
                        req.network=network.currentText
                        req.cold=cold.checked
                        host.send(req)
                    }
                }
            }
        }
    }
    Dialog {
        id: confirm
        anchors.centerIn: parent
        modal: true
        title: "Remove profile?"
        standardButtons: Dialog.Cancel | Dialog.Ok
        Label { text: "Only this profile will be removed. Android files stay on disk." }
        onAccepted: host.send({op:"remove",id:win.chosen.uid})
    }
    Dialog {
        id: setup
        title: "Set up Android 13"
        width: 610
        modal: true
        anchors.centerIn: parent
        closePolicy: win.downloading ? Popup.NoAutoClose : Popup.CloseOnEscape
        standardButtons: win.downloading ? Dialog.NoButton : Dialog.Close
        property bool offered: !win.managed && !!win.catalogData.revision
        onOpened: consent.checked=false
        ColumnLayout {
            width: parent.width
            spacing:12
            Label {
                text: win.whpx ? "Windows hypervisor detected" : "Check BIOS virtualization and Windows Hypervisor Platform"
                color: win.whpx ? "#04775a" : "#8a461d"
                font.bold:true
            }
            Label {
                Layout.fillWidth:true
                wrapMode:Text.Wrap
                text:setup.offered ? (win.catalogData.embedded ? "The source-built Windows engine is included. Download Android 13 and platform tools from Google for development. " : "Download Android Emulator, platform tools and the Android 13 development image from Google. ")+"No Android Studio or Java setup needed. Download: "+(win.catalogData.bytes/1e9).toFixed(2)+" GB. Allow "+Math.ceil(win.catalogData.disk/1e9)+" GB of free storage." : win.managed ? "Android 13 is ready. Choose New instance, then Managed Android 13." : "Connect a development SDK or an assembled runtime and rescan."
            }
            ScrollView {
                visible:setup.offered
                Layout.fillWidth:true
                Layout.preferredHeight:180
                contentWidth:availableWidth
                TextArea {
                    readOnly:true
                    selectByMouse:true
                    wrapMode:TextEdit.Wrap
                    textFormat:TextEdit.PlainText
                    text:win.catalogData.terms || ""
                }
            }
            CheckBox {
                id:consent
                visible:setup.offered
                enabled:!win.downloading
                text:"I accept the displayed terms for Android development."
            }
            Label {
                visible:win.downloadStatus!==""
                text:win.downloadStatus
                Layout.fillWidth:true
                wrapMode:Text.Wrap
                color:win.managed ? "#087958" : "#174caa"
            }
            RowLayout {
                ActionButton { text:"Official tools"; onClicked:Qt.openUrlExternally("https://developer.android.com/studio#command-tools") }
                ActionButton { text:"Rescan"; enabled:!win.downloading; onClicked:host.send({op:"refresh"}) }
                ActionButton {
                    text:win.downloading ? "Installing…" : "Download and install"
                    visible:setup.offered
                    primary:true
                    enabled:consent.checked && !win.downloading && !win.live.length
                    onClicked:{
                        if(host.freeSpace()<win.catalogData.disk){win.downloadStatus="Insufficient free space.";return}
                        win.downloading=true
                        win.downloadStatus="Starting download…"
                        host.send({op:"provision",accepted:win.catalogData.revision})
                    }
                }
            }
        }
    }
    Native.FileDialog {
        id: apk
        title: "Install trusted APK"
        nameFilters: ["Android packages (*.apk)"]
        onAccepted: host.install(win.targetId,selectedFile)
    }
    Dialog {
        id: remote
        anchors.centerIn:parent
        modal:true
        title:"Android controls"
        standardButtons: Dialog.Close
        Column {
            spacing:14
            Label { text:"Arrow keys · Enter · Backspace · XInput controller" }
            Row {
                spacing:10
                ActionButton { text:"Back"; onClicked:win.keypress(4) }
                ActionButton { text:"Home"; onClicked:win.keypress(3) }
                ActionButton { text:"Recents"; onClicked:win.keypress(187) }
                ActionButton { text:"Vol −"; onClicked:win.keypress(25) }
                ActionButton { text:"Vol +"; onClicked:win.keypress(24) }
            }
        }
    }
    Repeater {
        model: ["Up","Down","Left","Right","Return","Backspace"]
        delegate: Item {
            id: keyItem
            required property int index
            required property string modelData
            Shortcut { sequence: keyItem.modelData; enabled:remote.opened; onActivated:win.keypress([19,20,21,22,23,4][keyItem.index]) }
        }
    }
    Dialog {
        id:stopAll
        anchors.centerIn:parent
        title:"Stop all managed sessions?"
        modal:true
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { text:"Unsaved work in active Android apps may be lost." }
        onAccepted: win.live.forEach(r=>host.send({op:"stop",id:r.uid}))
    }
    Dialog {
        id:exitWarning
        anchors.centerIn:parent
        title:"Stop active devices first"
        modal:true
        standardButtons:Dialog.Ok
        Label { text:"Stop all devices before closing Androlator." }
    }
}
