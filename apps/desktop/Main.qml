import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Logic.js" as Logic

ApplicationWindow {
    id: win
    visible: true
    width: 1230
    height: 780
    minimumWidth: 960
    minimumHeight: 640
    title: "Androlator"
    color: "#f5f7fc"
    font.family: "Segoe UI"
    font.pixelSize: 14
    property var records: []
    property var devices: []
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
        function onProfiles(rows) {
            win.records = rows
            win.online = true
            win.note = ""
            if (create.opened) {
                create.close()
                search.clear()
                win.group = ""
            }
        }
        function onInventory(names) { win.devices = names }
        function onProblem(message) {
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
            Label { text: "◢  Androlator"; color: "white"; font.bold: true; font.pixelSize: 22; Layout.bottomMargin: 30; Layout.topMargin: 12 }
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
                    Layout.preferredHeight: 45
                    Layout.topMargin: index===2 ? 24 : 0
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
            Label { text: "ANDROID SDK"; font.bold: true; color: "#92a7cb" }
            Label { text: win.devices.length+" devices detected"; color: "white" }
            Label { text: "v0.1.0   /   Preview"; color: "#92a7cb"; Layout.topMargin: 14 }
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
                Label { text: "Host performance"; color: "white"; font.bold: true; font.pixelSize: 17 }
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
            ActionButton { text: "List"; primary: !win.grid; onClicked: win.grid=false }
            ActionButton { text: "Grid"; primary: win.grid; onClicked: win.grid=true }
            ActionButton { text: "+  New instance"; primary: true; enabled: win.online; onClicked: create.open() }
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
                    text: win.records.length ? "Try another group or search term." : "Save a profile or link an existing Android virtual device."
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
                cellHeight: win.grid ? 168 : 86
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: tile
                    required property var modelData
                    property bool ready: !!modelData.avd && win.devices.indexOf(modelData.avd)>=0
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
                            width: parent.width-(win.grid ? 32 : 225)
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
                            width: parent.width-(win.grid ? 32 : 225)
                            elide: Text.ElideRight
                            color: "#4d6284"
                            text: tile.modelData.kind+"  ·  "+tile.modelData.cores+" cores  ·  "+tile.modelData.ram+" GB  ·  "+(tile.modelData.avd || "Profile only")
                        }
                        Row {
                            anchors.right: parent.right
                            anchors.rightMargin: 14
                            y: win.grid ? 99 : 18
                            spacing: 8
                            ActionButton {
                                text: "Launch"
                                enabled: tile.ready
                                primary: true
                                onClicked: {
                                    let r=tile.modelData
                                    win.note=host.launch(r.avd,r.cores,r.ram) ? "Launch requested. Use the Android window to control and close this device." : "Launch failed. Check the SDK and device."
                                }
                            }
                            ActionButton { text: "Remove"; onClicked: { win.chosen=tile.modelData; confirm.open() } }
                        }
                    }
                }
            }
        }
    }
    Dialog {
        id: create
        anchors.centerIn: parent
        title: "New instance"
        modal: true
        width: 440
        onOpened: {
            issue.text=""
            profileName.clear()
            avd.currentIndex=0
            profileName.forceActiveFocus()
        }
        ColumnLayout {
            width: parent.width
            spacing: 12
            TextField { id: profileName; Layout.fillWidth: true; placeholderText: "Profile name"; maximumLength: 48 }
            ComboBox { id: kind; Layout.fillWidth: true; model: ["Phone","Tablet"] }
            Label { text: "Android virtual device" }
            ComboBox { id: avd; Layout.fillWidth: true; model: ["Profile only"].concat(Array.from(win.devices)) }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: avd.currentIndex>0 ? "Uses your existing SDK device and its data." : "This saves settings only. To launch Android, create an AVD in Android Studio and restart Androlator before linking it."
                color: "#536582"
            }
            RowLayout {
                Label { text: "Cores" }
                SpinBox { id: cores; from: 1; to: 8; value: 2 }
                Label { text: "RAM (GB)" }
                SpinBox { id: ram; from: 1; to: 16; value: 2 }
            }
            Label { id: issue; visible: !!text; color: "#ad3434"; Layout.fillWidth: true; wrapMode: Text.Wrap }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                ActionButton { text: "Cancel"; onClicked: create.close() }
                ActionButton {
                    text: "Save profile"
                    primary: true
                    enabled: profileName.text.trim().length>0
                    onClicked: host.send(Logic.config(profileName.text,kind.currentText,avd.currentIndex>0 ? avd.currentText : "",cores.value,ram.value))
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
}
