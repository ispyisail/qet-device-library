// SPDX-License-Identifier: GPL-2.0-or-later
// Draws a project from a script, with QElectroTech's own code for device types.
//   probe <device type folder> <elements folder> <script.js> <empty.qet>
// The script gets "qet", QElectroTech's scripting interface, and "lib": place a
// device's head and its parts from a device type, which "qet" cannot do yet.
#include "ElementsCollection/elementslocation.h"
#include "devicetype/devicetype.h"
#include "devicetype/devicetypeassign.h"
#include "devicetype/devicetypecheck.h"
#include "devicetype/devicetypeplacement.h"
#include "diagram.h"
#include "qetapp.h"
#include "qetgraphicsitem/element.h"
#include "qetgraphicsitem/terminal.h"
#include "qetproject.h"
#include "scripting/qetscriptapi.h"

#include <QApplication>
#include <QFile>
#include <QJSEngine>
#include <QSettings>
#include <QTextStream>
#include <QUndoStack>

class Lib : public QObject
{
	Q_OBJECT
	QETProject *m_project;
	QetScriptApi *m_api;
	QString m_types;

	Element *find(int folio, const QString &uuid) const
	{
		Diagram *d = m_project->folios().value(folio);
		if (d) for (Element *e : d->elements()) if (e->uuid().toString() == uuid) return e;
		return nullptr;
	}
	QString fail(const QString &why) { qCritical().noquote() << "lib:" << why; failures++; return QString(); }

public:
	int failures = 0;
	Lib(QETProject *p, QetScriptApi *a, const QString &types) : m_project(p), m_api(a), m_types(types) {}

	Q_INVOKABLE void print(const QString &text) { QTextStream(stdout) << text << "\n"; }
	Q_INVOKABLE void problem(const QString &text) { fail(text); }
	Q_INVOKABLE QStringList types() { return DeviceTypeLibrary::names(m_types); }
	Q_INVOKABLE int partCount(const QString &type) { return DeviceTypeLibrary::load(type, m_types).parts.size(); }
	Q_INVOKABLE QString partKind(const QString &type, int part) { return DeviceTypeLibrary::load(type, m_types).parts.value(part).kind; }
	Q_INVOKABLE int wayCount(const QString &type, int part) { return DeviceTypeLibrary::load(type, m_types).parts.value(part).symbols.size(); }
	/// The terminals of a placed symbol: "name x y", from its insertion point
	Q_INVOKABLE QStringList terminals(int folio, const QString &uuid)
	{
		QStringList list;
		if (Element *e = find(folio, uuid))
			for (Terminal *t : e->terminals()) {
				const QPointF p = e->mapFromScene(t->dockConductor());
				list << QString("%1 %2 %3").arg(t->baseName()).arg(qRound(p.x())).arg(qRound(p.y()));
			}
		list.sort();
		return list;
	}
	Q_INVOKABLE QString drawing(int folio, const QString &uuid) { Element *e = find(folio, uuid); return e ? e->name() : QString(); }
	Q_INVOKABLE QStringList pins(const QString &type, int part, int way) { return DeviceTypeLibrary::load(type, m_types).parts.value(part).symbols.value(way).pins; }

	/// The first part of a device: its symbol, taking the type (DeviceTypeAssign, as the dialog does)
	Q_INVOKABLE QString head(int folio, const QString &type_name, const QString &label, double x, double y, int way = 0)
	{
		const DeviceType type = DeviceTypeLibrary::load(type_name, m_types);
		if (type.isNull() || type.parts.isEmpty()) return fail("no device type " + type_name);
		m_project->setDeviceType(type);
		const QString uuid = m_api->addElement(folio, type.parts.first().symbols.value(way).location, x, y);
		Element *symbol = find(folio, uuid);
		if (!symbol) return fail(type_name + ": its first symbol could not be placed");
		// The label comes last: a second terminal of a strip would find the strip's type already drawn
		const auto device = DeviceTypeAssign::deviceOf(symbol, type);
		for (const auto &choice : DeviceTypeAssign::choices(symbol, device)) {
			if (choice.part != 0 || choice.way != way || !choice.possible) continue;
			QString error;
			Element *fresh = DeviceTypeAssign::apply(symbol, device, choice, &error);
			if (!fresh) return fail(type_name + ": " + error);
			m_api->setElementInfo(folio, fresh->uuid().toString(), "label", label);
			return fresh->uuid().toString();
		}
		return fail(type_name + ": QElectroTech offers no way to take part 1");
	}

	/// Another part of that device, on any sheet (DeviceTypePlacement, as "Place" in the check's list does)
	Q_INVOKABLE QString part(int head_folio, const QString &head_uuid, int part, int way, int folio, double x, double y)
	{
		Element *head = find(head_folio, head_uuid);
		if (!head) return fail("no such head");
		const auto device = DeviceTypeCheck::checkDevice(head);
		const ElementsLocation location = DeviceTypePlacement::symbolFor(device, part, way);
		if (!location.exist()) return fail(device.typeName + QString(": part %1 way %2 cannot be placed").arg(part).arg(way));
		const QString path = location.isProject() ? "embed://" + location.collectionPath(false) : location.collectionPath();
		const QString uuid = m_api->addElement(folio, path, x, y);
		Element *placed = find(folio, uuid);
		if (!placed) return fail(device.typeName + ": could not place " + path);
		auto *undo = new QUndoCommand();
		DeviceTypePlacement::finish(placed, device, part, way, undo);
		m_project->undoStack()->push(undo);
		return uuid;
	}
};

int main(int argc, char **argv)
{
	QApplication app(argc, argv);
	QCoreApplication::setOrganizationName("qet-device-library-test");
	QCoreApplication::setApplicationName("probe");
	const QStringList args = app.arguments();
	if (args.size() != 5) { qCritical("usage: probe <types> <elements> <script.js> <empty.qet>"); return 2; }
	QSettings().setValue("elements-collections/company-collection-path", args.at(2));
	QETApp::resetCollectionsPath();

	QETProject project(args.at(4));
	if (project.state() != QETProject::Ok) { qCritical("the project does not open"); return 2; }
	QFile file(args.at(3));
	if (!file.open(QIODevice::ReadOnly)) return 2;
	QJSEngine engine;
	QetScriptApi api(&project);
	Lib lib(&project, &api, args.at(1));
	QJSEngine::setObjectOwnership(&api, QJSEngine::CppOwnership);
	QJSEngine::setObjectOwnership(&lib, QJSEngine::CppOwnership);
	engine.globalObject().setProperty("qet", engine.newQObject(&api));
	engine.globalObject().setProperty("lib", engine.newQObject(&lib));
	const QJSValue result = engine.evaluate(QString::fromUtf8(file.readAll()), args.at(3));
	if (result.isError()) {
		qCritical().noquote() << "script line" << result.property("lineNumber").toInt() << result.toString();
		return 1;
	}
	return lib.failures ? 1 : 0;
}
#include "probe.moc"
