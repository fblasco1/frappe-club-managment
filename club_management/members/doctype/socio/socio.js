frappe.ui.form.on("Socio", {
	refresh(frm) {
		const es_secretaria =
			frappe.user.has_role("Secretaria") || frappe.user.has_role("System Manager");
		if (!es_secretaria) {
			return;
		}
		if (!frm.is_new() && frm.doc.nombre_completo) {
			frm.page.set_title(frm.doc.nombre_completo);
		}
		frm.set_df_property("grupo_familiar", "hidden", 1);
		frm.set_df_property("solicitud_origen", "hidden", 1);
		if (frm.is_new()) {
			frm.set_df_property("numero_socio", "read_only", 0);
			frm.set_df_property(
				"numero_socio",
				"description",
				__(
					"Opcional. Si se deja vacío se asigna el siguiente número disponible. Debe ser único."
				)
			);
		} else {
			frm.set_df_property("numero_socio", "read_only", 1);
		}
		if (frm.is_new()) {
			club_management_socio_desk.relax_adjuntos_alta_manual(frm);
			club_management_socio_desk.relax_tutor_alta_manual(frm);
			club_management_socio_desk.add_alta_guiada_button(frm);
			if (!frm._alta_guiada_opened) {
				frm._alta_guiada_opened = true;
				club_management_socio_alta_guiada.open(frm);
			}
			return;
		}
		club_management_socio_desk.relax_validacion_edicion_secretaria(frm);
		club_management_socio_desk.add_operaciones_buttons(frm);
		club_management_socio_desk.render_datos_criticos_alert(frm);
		club_management_socio_desk.render_inscripciones(frm);
		club_management_socio_desk.render_becas(frm);
		club_management_socio_desk.render_bonificaciones_activas(frm);
		club_management_socio_desk.render_deuda_pendiente(frm);
		club_management_socio_desk.render_historial_pagos(frm);
	},
	categoria(frm) {
		if (!(frappe.user.has_role("Secretaria") || frappe.user.has_role("System Manager"))) {
			return;
		}
		if (frm.is_new()) {
			club_management_socio_desk.relax_tutor_alta_manual(frm);
			return;
		}
		club_management_socio_desk.relax_validacion_edicion_secretaria(frm);
	},
});

frappe.provide("club_management_socio_desk");

/** Edición Desk de un Socio existente por Secretaría / System Manager. */
club_management_socio_desk.es_edicion_secretaria_socio = function (frm) {
	if (!frm || frm.doctype !== "Socio" || frm.is_new()) {
		return false;
	}
	return (
		frappe.user.has_role("Secretaria") || frappe.user.has_role("System Manager")
	);
};

/**
 * Frappe v16 valida mandatory en cliente (`check_mandatory`, incluye
 * `mandatory_depends_on`). Parche global al cargar el script: no depende de
 * override de `frm.save` ni de flags asíncronos.
 */
(function patch_socio_mandatory_secretaria() {
	if (frappe.ui.form._club_socio_mandatory_patched) {
		return;
	}
	frappe.ui.form._club_socio_mandatory_patched = true;

	const original_check_mandatory = frappe.ui.form.check_mandatory;
	frappe.ui.form.check_mandatory = function (frm) {
		if (club_management_socio_desk.es_edicion_secretaria_socio(frm)) {
			return true;
		}
		return original_check_mandatory(frm);
	};

	const original_ui_save = frappe.ui.form.save;
	frappe.ui.form.save = function (frm, action, callback, btn) {
		if (club_management_socio_desk.es_edicion_secretaria_socio(frm)) {
			void club_management_socio_desk.advertir_datos_criticos_faltantes(frm, {
				al_guardar: true,
			});
		}
		return original_ui_save(frm, action, callback, btn);
	};
})();

club_management_socio_desk._CAMPOS_ALTA_MANUAL = [
	"numero_socio",
	"nombre",
	"apellido",
	"dni",
	"nacionalidad",
	"fecha_nacimiento",
	"genero",
	"email",
	"telefono_fijo",
	"telefono_movil",
	"calle",
	"numero",
	"piso",
	"departamento",
	"provincia",
	"ciudad",
	"localidad_barrio",
	"codigo_postal",
	"categoria",
	"foto_perfil",
	"dni_frente",
	"dni_dorso",
	"ficha_medica",
	"comprobante_jubilado",
	"tipo_tutor",
	"tutor",
];

club_management_socio_desk.relax_adjuntos_alta_manual = function (frm) {
	const adjuntos = ["foto_perfil", "dni_frente", "dni_dorso", "ficha_medica", "comprobante_jubilado"];
	for (const fieldname of adjuntos) {
		frm.set_df_property(fieldname, "reqd", 0);
		frm.set_df_property(fieldname, "hidden", 1);
	}
	frm.set_df_property("documentos_section", "hidden", 1);
};

/** Tutor opcional en alta Desk (queda como dato crítico si falta en Menor). */
club_management_socio_desk.relax_tutor_alta_manual = function (frm) {
	for (const fieldname of ["tipo_tutor", "tutor"]) {
		frm.set_df_property(fieldname, "reqd", 0);
		frm.set_df_property(fieldname, "mandatory_depends_on", "");
	}
};

club_management_socio_desk.relax_adjuntos_edicion_secretaria = function (frm) {
	const adjuntos = ["foto_perfil", "dni_frente", "dni_dorso", "ficha_medica", "comprobante_jubilado"];
	for (const fieldname of adjuntos) {
		frm.set_df_property(fieldname, "reqd", 0);
		frm.set_df_property(fieldname, "hidden", 0);
	}
	frm.set_df_property("documentos_section", "hidden", 0);
};

/** Quita obligatoriedad Desk de campos críticos pero no bloqueantes en edición. */
club_management_socio_desk.relax_validacion_edicion_secretaria = function (frm) {
	club_management_socio_desk.relax_adjuntos_edicion_secretaria(frm);
	const opcionales_en_edicion = [
		"email",
		"telefono_movil",
		"calle",
		"ciudad",
		"provincia",
		"localidad_barrio",
		"codigo_postal",
		"tipo_tutor",
		"tutor",
	];
	for (const fieldname of opcionales_en_edicion) {
		frm.set_df_property(fieldname, "reqd", 0);
	}
};

club_management_socio_desk.fetch_datos_criticos_faltantes = function (frm) {
	return frappe
		.xcall("club_management.members.api.socio_operaciones_desk.list_datos_criticos_faltantes_desk", {
			doc: frm.doc,
		})
		.then((rows) => rows || []);
};

club_management_socio_desk.advertir_datos_criticos_faltantes = async function (frm, opts = {}) {
	const faltantes = await club_management_socio_desk.fetch_datos_criticos_faltantes(frm);
	if (!faltantes.length) {
		return [];
	}
	const labels = faltantes.map((row) => row.label).join(", ");
	const mensaje = opts.al_guardar
		? __("Se guardará el socio, pero aún faltan datos críticos: {0}", [labels])
		: __("Faltan datos críticos: {0}", [labels]);
	if (opts.al_guardar) {
		frappe.show_alert({ message: mensaje, indicator: "orange" }, 7);
	} else {
		frappe.msgprint({
			title: __("Datos críticos incompletos"),
			message: mensaje,
			indicator: "orange",
		});
	}
	return faltantes;
};

club_management_socio_desk.render_datos_criticos_alert = function (frm) {
	const $host = frm.layout.wrapper.find(".club-datos-criticos-alert");
	$host.remove();
	club_management_socio_desk.fetch_datos_criticos_faltantes(frm).then((faltantes) => {
		if (!faltantes.length) {
			return;
		}
		const labels = faltantes.map((row) => row.label).join(", ");
		const $alert = $(`
			<div class="club-datos-criticos-alert alert alert-warning" role="status" style="margin: 0.75rem 0;">
				<strong>${__("Datos críticos incompletos")}</strong>
				<div class="small">${frappe.utils.escape_html(labels)}</div>
			</div>
		`);
		frm.layout.wrapper.prepend($alert);
	});
};

club_management_socio_desk.add_alta_guiada_button = function (frm) {
	frm.page.set_primary_action(__("Alta de Socio"), () =>
		club_management_socio_alta_guiada.open(frm)
	);
};

club_management_socio_desk.add_operaciones_buttons = function (frm) {
	const estado = frm.doc.estado;
	const group = __("Operación Secretaría");

	if (estado === "Pendiente de Pago") {
		frm.add_custom_button(
			__("Omitir pago (alta manual)"),
			() => club_management_socio_desk.call_op(frm, "omitir_pago"),
			group
		);
	}
	if (["Pendiente de Pago", "Pendiente de Inscripción", "Suspendido", "Pendiente de Validación"].includes(estado)) {
		frm.add_custom_button(__("Activar socio"), () => club_management_socio_desk.call_op(frm, "activar_socio"), group);
	}
	if (club_management_socio_desk.ESTADOS_INSCRIBIBLES.includes(estado)) {
		frm.add_custom_button(
			__("Inscribir en actividades"),
			() => club_management_socio_desk.dialog_inscripcion(frm),
			group
		);
	}
	if (estado === "Activo") {
		frm.add_custom_button(
			__("Marcar moroso"),
			() => club_management_socio_desk.call_op(frm, "marcar_socio_moroso"),
			group
		);
		frm.add_custom_button(
			__("Suspender"),
			() => club_management_socio_desk.prompt_motivo(frm, "suspender_socio_desk"),
			group
		);
	}
	if (estado === "Moroso") {
		frm.add_custom_button(
			__("Reactivar"),
			() => club_management_socio_desk.call_op(frm, "reactivar_socio_desk"),
			group
		);
	}
	if (estado === "Baja") {
		frm.add_custom_button(
			__("Dar de alta"),
			() => club_management_socio_desk.prompt_motivo(frm, "dar_alta"),
			group
		);
		frm.add_custom_button(
			__("Corregir fecha de baja"),
			() => club_management_socio_desk.prompt_fecha_baja(frm, "corregir_fecha_baja"),
			group
		);
	}
	if (["Activo", "Moroso", "Suspendido", "Pendiente de Pago", "Pendiente de Inscripción"].includes(estado)) {
		frm.add_custom_button(
			__("Dar de baja"),
			() => club_management_socio_desk.prompt_baja(frm),
			group
		);
	}
	const es_no_socio = frm.doc.categoria === club_management_socio_desk.CATEGORIA_NO_SOCIO;
	if (estado !== "Baja") {
		frm.add_custom_button(__("Crear beca"), () => club_management_socio_desk.crear_beca(frm), group);
		frm.add_custom_button(
			__("Nueva bonificación arancel"),
			() => club_management_socio_desk.crear_bonificacion_arancel(frm),
			group
		);
		frm.add_custom_button(
			__("Nueva bonificación recurrente"),
			() => club_management_socio_desk.crear_bonificacion_recurrente(frm),
			group
		);
		if (es_no_socio) {
			frm.add_custom_button(
				__("Convertir a socio"),
				() => club_management_socio_desk.dialog_convertir_no_socio(frm),
				group
			);
		} else {
			frm.add_custom_button(
				__("Corregir número de socio"),
				() => club_management_socio_desk.dialog_corregir_numero(frm),
				group
			);
		}
	}

	const cobranza = __("Cobranza manual");
	if (estado !== "Baja") {
		frm.add_custom_button(
			__("Cobrar quincena / entrenamiento gimnasio"),
			() => club_management_socio_desk.dialog_pase_gimnasio(frm),
			cobranza
		);
		frm.add_custom_button(
			__("Cobrar paquete colonia"),
			() => club_management_socio_desk.dialog_paquete_colonia(frm),
			cobranza
		);
	}
	frm.add_custom_button(
		__("Nuevo cargo extra"),
		() => club_management_socio_desk.nuevo_cargo_extra(frm),
		cobranza
	);
	frm.add_custom_button(__("Generar cargo"), () => club_management_socio_desk.generar_cargo(frm), cobranza);
	frm.add_custom_button(
		__("Cancelar factura impaga"),
		() => club_management_socio_desk.dialog_cancelar_factura_impaga(frm),
		cobranza
	);
	if (flt(frm.doc.saldo_deuda) > 0) {
		frm.add_custom_button(
			__("Registrar cobro"),
			() => club_management_socio_desk.dialog_registrar_cobro(frm),
			cobranza
		);
	}
	frm.add_custom_button(
		__("Actualizar saldo deuda"),
		() => club_management_socio_desk.actualizar_saldo(frm),
		cobranza
	);
};

club_management_socio_desk.dialog_corregir_numero = function (frm) {
	frappe.prompt(
		[
			{
				fieldname: "nuevo_numero",
				fieldtype: "Int",
				label: __("Nuevo número de socio"),
				reqd: 1,
				description: __(
					"Usar cuando el número actual es provisional. Actualiza el identificador y todos los vínculos."
				),
			},
		],
		(values) => {
			frappe.confirm(
				__(
					"¿Cambiar el número de socio de {0} a {1}? Esta acción renombra el documento.",
					[frm.doc.name, values.nuevo_numero]
				),
				() => {
					frappe.call({
						method: "club_management.members.api.socio_operaciones_desk.corregir_numero_socio",
						args: { socio: frm.doc.name, nuevo_numero: values.nuevo_numero },
						freeze: true,
						callback(r) {
							if (!r.exc && r.message && r.message.socio) {
								frappe.show_alert({
									message: __("Número actualizado: {0}", [r.message.socio]),
									indicator: "green",
								});
								frappe.set_route("Form", "Socio", r.message.socio);
							}
						},
					});
				}
			);
		},
		__("Corregir número de socio"),
		__("Confirmar")
	);
};

club_management_socio_desk.call_op = function (frm, method, extra_args = {}) {
	frappe.call({
		method: `club_management.members.api.socio_operaciones_desk.${method}`,
		args: { socio: frm.doc.name, ...extra_args },
		freeze: true,
		callback(r) {
			if (!r.exc) {
				frappe.show_alert({ message: __("Estado actualizado"), indicator: "green" });
				frm.reload_doc();
			}
		},
	});
};

club_management_socio_desk.prompt_motivo = function (frm, method, opts = {}) {
	frappe.prompt(
		[{ fieldname: "motivo", fieldtype: "Small Text", label: __("Motivo"), reqd: !!opts.require_motivo }],
		(values) => club_management_socio_desk.call_op(frm, method, { motivo: values.motivo }),
		__("Confirmar"),
		__("Continuar")
	);
};

club_management_socio_desk.prompt_baja = function (frm) {
	frappe.prompt(
		[
			{
				fieldname: "fecha_baja",
				fieldtype: "Date",
				label: __("Fecha de baja"),
				reqd: 1,
				default: frappe.datetime.get_today(),
				description: __("Usá la fecha real si la baja fue en el sistema anterior."),
			},
			{ fieldname: "motivo", fieldtype: "Small Text", label: __("Motivo"), reqd: 1 },
		],
		(values) =>
			club_management_socio_desk.call_op(frm, "dar_baja", {
				motivo: values.motivo,
				fecha_baja: values.fecha_baja,
			}),
		__("Dar de baja"),
		__("Continuar")
	);
};

club_management_socio_desk.prompt_fecha_baja = function (frm, method) {
	frappe.prompt(
		[
			{
				fieldname: "fecha_baja",
				fieldtype: "Date",
				label: __("Fecha de baja"),
				reqd: 1,
				default: frm.doc.fecha_baja || frappe.datetime.get_today(),
			},
		],
		(values) => club_management_socio_desk.call_op(frm, method, { fecha_baja: values.fecha_baja }),
		__("Corregir fecha de baja"),
		__("Guardar")
	);
};

club_management_socio_desk.dialog_inscripcion = function (frm) {
	const d = new frappe.ui.Dialog({
		title: __("Inscribir en actividades"),
		fields: [
			{
				fieldname: "actividad",
				fieldtype: "Link",
				label: __("Actividad"),
				options: "Actividad",
				get_query: () => ({ filters: { habilitada: 1 } }),
				reqd: 1,
				onchange: () => club_management.inscripcion_cascada.load_grupos_dialog(d),
			},
			{
				fieldname: "grupo",
				fieldtype: "Link",
				label: __("Grupo / tira"),
				options: "Grupo Actividad",
				get_query: () => {
					const actividad = d.get_value("actividad");
					return actividad
						? { filters: { actividad, habilitada: 1 } }
						: { filters: { name: ["in", []] } };
				},
				onchange: () => club_management.inscripcion_cascada.load_equipos_dialog(d),
			},
			{
				fieldname: "equipo",
				fieldtype: "Link",
				label: __("Equipo / categoría"),
				options: "Equipo Actividad",
				get_query: () => {
					const grupo = d.get_value("grupo");
					return grupo
						? { filters: { grupo_actividad: grupo, habilitada: 1 } }
						: { filters: { name: ["in", []] } };
				},
			},
			{
				fieldname: "selecciones_json",
				fieldtype: "Small Text",
				label: __("Actividades en cola"),
				read_only: 1,
				hidden: 1,
			},
		],
		primary_action_label: __("Confirmar inscripción"),
		primary_action() {
			club_management.inscripcion_cascada
				.collect_selecciones_dialog(d)
				.then((selecciones) => {
					const ejecutar = (confirmar_excepcion) => {
						frappe.call({
							method: "club_management.members.api.socio_operaciones_desk.inscribir_actividades",
							args: {
								socio: frm.doc.name,
								selecciones: JSON.stringify(selecciones),
								confirmar_excepcion_antiguedad: confirmar_excepcion ? 1 : 0,
							},
							freeze: true,
							callback(r) {
								if (r.exc) return;
								const msg = r.message || {};
								if (msg.status === "requiere_confirmacion_antiguedad") {
									const advs = msg.advertencias || [];
									const detalle = advs
										.map((a) => {
											const act = frappe.utils.escape_html(a.actividad || "");
											const meses = cint(a.meses_requeridos);
											return __(
												"<li><b>{0}</b>: requiere {1} meses de antigüedad</li>",
												[act, meses]
											);
										})
										.join("");
									frappe.confirm(
										__(
											"<p>El socio no cumple con la antigüedad requerida:</p><ul>{0}</ul><p>¿Estás seguro de que querés confirmar la inscripción?</p>",
											[detalle]
										),
										() => ejecutar(true)
									);
									return;
								}
								d.hide();
								frm.reload_doc();
								frappe.show_alert({
									message: msg.excepcion_antiguedad_registrada
										? __("Inscripción registrada (excepción de antigüedad auditada)")
										: __("Inscripción registrada"),
									indicator: "green",
								});
							},
						});
					};
					ejecutar(false);
				})
				.catch(() => {});
		},
		secondary_action_label: __("Agregar otra actividad"),
		secondary_action() {
			club_management.inscripcion_cascada.push_selection_dialog(d).catch(() => {});
		},
	});
	d.show();
	club_management.inscripcion_cascada.setup_dialog_cascada(d);
};

club_management_socio_desk.load_equipos = function (d) {
	club_management.inscripcion_cascada.load_equipos_dialog(d);
};

club_management_socio_desk.load_grupos = function (d) {
	club_management.inscripcion_cascada.load_grupos_dialog(d);
};

club_management_socio_desk.nuevo_cargo_extra = function (frm) {
	frappe.call({
		method: "club_management.members.api.cargo_extra_desk.list_conceptos_cargo_extra",
		args: { socio: frm.doc.name },
		freeze: true,
		callback(r) {
			if (r.exc) return;
			const conceptos = r.message || [];
			if (!conceptos.length) {
				frappe.msgprint(
					__("No hay conceptos de cargo extra para este socio (actividades + generales).")
				);
				return;
			}
			club_management_socio_desk.dialog_nuevo_cargo_extra(frm, conceptos);
		},
	});
};

club_management_socio_desk.dialog_nuevo_cargo_extra = function (frm, conceptos) {
	const codes = conceptos.map((c) => c.item_code);
	const by_code = {};
	conceptos.forEach((c) => {
		by_code[c.item_code] = c;
	});
	const mes_corriente_dia_1 = frappe.datetime.month_start(frappe.datetime.get_today());
	const sync_fecha_desde_label = (dialog) => {
		const unico = dialog.get_value("modo_cobro") === "Unico";
		const field = dialog.get_field("fecha_desde");
		if (!field) return;
		field.df.label = unico
			? __("Período deuda (día 1 del mes)")
			: __("Vigente desde");
		field.df.description = unico
			? __("Usá el día 1 del mes de la deuda (p. ej. septiembre aunque cobres en octubre).")
			: "";
		field.refresh();
	};
	const d = new frappe.ui.Dialog({
		title: __("Nuevo cargo extra"),
		fields: [
			{
				fieldname: "tipo_cargo",
				fieldtype: "Select",
				label: __("Tipo de cargo"),
				options: "Cuota Federativa\nMulta\nViaje\nOtro",
				default: "Multa",
				reqd: 1,
				onchange() {
					const tipo = d.get_value("tipo_cargo");
					if (tipo === "Cuota Federativa") {
						d.set_value("modo_cobro", "Recurrente");
						const fed_codes = codes.filter((c) =>
							String(c || "").startsWith("ICDPE-CUOTA-FEDERATIVA-")
						);
						const item_field = d.get_field("item");
						if (item_field) {
							item_field.get_query = () => ({
								filters: {
									name: ["in", fed_codes.length ? fed_codes : codes],
								},
							});
						}
						if (fed_codes.length && !fed_codes.includes(d.get_value("item"))) {
							d.set_value("item", fed_codes[0]);
						}
					} else {
						d.set_value("modo_cobro", "Unico");
						const item_field = d.get_field("item");
						if (item_field) {
							item_field.get_query = () => ({
								filters: { name: ["in", codes] },
							});
						}
					}
					if (!d.get_value("titulo")) {
						d.set_value("titulo", tipo);
					}
					sync_fecha_desde_label(d);
				},
			},
			{
				fieldname: "titulo",
				fieldtype: "Data",
				label: __("Título"),
				reqd: 1,
			},
			{
				fieldname: "modo_cobro",
				fieldtype: "Select",
				label: __("Modo de cobro"),
				options: "Unico\nRecurrente",
				default: "Unico",
				reqd: 1,
				onchange() {
					sync_fecha_desde_label(d);
					if (d.get_value("modo_cobro") === "Unico") {
						const actual = d.get_value("fecha_desde");
						if (!actual || actual === frappe.datetime.get_today()) {
							d.set_value("fecha_desde", mes_corriente_dia_1);
						}
					}
				},
			},
			{
				fieldname: "item",
				fieldtype: "Link",
				label: __("Concepto"),
				options: "Item",
				reqd: 1,
				get_query: () => {
					const tipo = d.get_value("tipo_cargo");
					if (tipo === "Cuota Federativa") {
						const fed_codes = codes.filter((c) =>
							String(c || "").startsWith("ICDPE-CUOTA-FEDERATIVA-")
						);
						return {
							filters: {
								name: ["in", fed_codes.length ? fed_codes : codes],
							},
						};
					}
					return { filters: { name: ["in", codes] } };
				},
				onchange() {
					const code = d.get_value("item");
					const concepto = by_code[code];
					if (!concepto) return;
					if (!d.get_value("titulo")) {
						d.set_value("titulo", concepto.item_name || code);
					}
					const rate = flt(concepto.standard_rate);
					if (rate > 0 && !flt(d.get_value("monto"))) {
						d.set_value("monto", rate);
					}
				},
			},
			{
				fieldname: "monto",
				fieldtype: "Currency",
				label: __("Monto"),
				reqd: 1,
			},
			{
				fieldname: "fecha_desde",
				fieldtype: "Date",
				label: __("Período deuda (día 1 del mes)"),
				default: mes_corriente_dia_1,
				reqd: 1,
				description: __(
					"Usá el día 1 del mes de la deuda (p. ej. septiembre aunque cobres en octubre)."
				),
			},
			{
				fieldname: "fecha_hasta",
				fieldtype: "Date",
				label: __("Vigente hasta"),
				depends_on: "eval:doc.modo_cobro==='Recurrente'",
				mandatory_depends_on: "eval:doc.modo_cobro==='Recurrente'",
			},
			{
				fieldname: "facturar_mes_corriente",
				fieldtype: "Check",
				label: __("Facturar este mes ahora (para poder cobrarlo)"),
				default: 1,
				depends_on: "eval:doc.modo_cobro==='Recurrente'",
			},
			{
				fieldname: "observaciones",
				fieldtype: "Small Text",
				label: __("Observaciones"),
			},
		],
		primary_action_label: __("Crear y facturar"),
		primary_action(values) {
			if (values.modo_cobro === "Recurrente" && !values.fecha_hasta) {
				frappe.msgprint(__("Indicá la fecha hasta para cargos recurrentes."));
				return;
			}
			d.hide();
			frappe.call({
				method: "club_management.members.api.cargo_extra_desk.crear_cargo_extra",
				args: {
					socio: frm.doc.name,
					titulo: values.titulo,
					tipo_cargo: values.tipo_cargo,
					modo_cobro: values.modo_cobro,
					item: values.item,
					monto: values.monto,
					fecha_desde: values.fecha_desde,
					fecha_hasta: values.fecha_hasta,
					observaciones: values.observaciones,
					facturar_mes_corriente: values.facturar_mes_corriente ? 1 : 0,
				},
				freeze: true,
				callback(res) {
					if (res.exc || !res.message) return;
					const msg = res.message;
					frm.reload_doc();
					const invoices = msg.sales_invoices || (msg.sales_invoice ? [msg.sales_invoice] : []);
					if (invoices.length) {
						frappe.confirm(
							__("Cargo facturado ({0}). ¿Registrar cobro ahora?", [invoices.join(", ")]),
							() => {
								frappe.call({
									method: "club_management.members.api.cobranza_desk.list_facturas_pendientes",
									args: { socio: frm.doc.name },
									callback(pend) {
										if (pend.exc) return;
										const wanted = new Set(invoices);
										const rows = (pend.message || []).filter((row) =>
											wanted.has(row.name)
										);
										if (!rows.length) {
											frappe.msgprint(__("No hay saldo pendiente para cobrar."));
											return;
										}
										club_management_socio_desk.prompt_cobro_multi_factura(frm, rows);
									},
								});
							}
						);
					} else {
						frappe.msgprint(
							__(
								"Cargo recurrente creado. Usá «Generar cargo» o abrí el cargo y «Facturar mes corriente» para cobrarlo."
							)
						);
					}
				},
			});
		},
	});
	d.show();
};

club_management_socio_desk.crear_beca = function (frm) {
	frappe.route_options = { socio: frm.doc.name };
	frappe.new_doc("Beca Socio");
};

club_management_socio_desk.crear_bonificacion_arancel = function (frm) {
	frappe.route_options = { socio: frm.doc.name };
	frappe.new_doc("Bonificacion Arancel");
};

club_management_socio_desk.CATEGORIA_NO_SOCIO = "No Socio";
club_management_socio_desk.ESTADOS_INSCRIBIBLES = ["Pendiente de Inscripción", "Activo", "Vitalicio"];
club_management_socio_desk.TIPOS_PASE_GIMNASIO = [
	"Entrenamiento por Hora Gimnasio",
	"Quincena Gimnasio",
	"Entrenamiento Personalizado Gimnasio",
];

club_management_socio_desk.crear_bonificacion_recurrente = function (frm) {
	frappe.route_options = { socio: frm.doc.name };
	frappe.new_doc("Bonificacion Recurrente");
};

club_management_socio_desk.dialog_pase_gimnasio = function (frm) {
	frappe.call({
		method: "club_management.members.api.gimnasio_desk.precios_pases_gimnasio",
		callback(r) {
			const precios = r.message || {};
			const tipos = club_management_socio_desk.TIPOS_PASE_GIMNASIO;
			const d = new frappe.ui.Dialog({
				title: __("Cobrar quincena / entrenamiento gimnasio"),
				fields: [
					{
						fieldname: "tipo",
						fieldtype: "Select",
						label: __("Concepto"),
						options: tipos.join("\n"),
						default: tipos[0],
						reqd: 1,
						onchange() {
							d.set_value("monto", flt(precios[d.get_value("tipo")]) || null);
						},
					},
					{
						fieldname: "monto",
						fieldtype: "Currency",
						label: __("Monto"),
						default: flt(precios[tipos[0]]) || null,
						reqd: 1,
					},
					{
						fieldname: "registrar_pago",
						fieldtype: "Check",
						label: __("Registrar el pago ahora"),
						default: 1,
					},
					{
						fieldname: "mode_of_payment",
						fieldtype: "Link",
						label: __("Medio de pago"),
						options: "Mode of Payment",
						default: "Cash",
						depends_on: "eval:doc.registrar_pago",
						mandatory_depends_on: "eval:doc.registrar_pago",
					},
				],
				primary_action_label: __("Generar"),
				primary_action(values) {
					frappe.call({
						method: "club_management.members.api.gimnasio_desk.generar_cargo_gimnasio_desk",
						args: {
							socio: frm.doc.name,
							tipo: values.tipo,
							monto: values.monto,
							registrar_pago: values.registrar_pago ? 1 : 0,
							mode_of_payment: values.mode_of_payment,
						},
						freeze: true,
						callback(res) {
							if (res.exc || !res.message) {
								return;
							}
							d.hide();
							const msg = res.message.payment_entry
								? __("Cargo {0} facturado y cobrado.", [res.message.cargo])
								: __("Cargo {0} facturado (pendiente de cobro).", [res.message.cargo]);
							frappe.show_alert({ message: frappe.utils.escape_html(msg), indicator: "green" });
							frm.reload_doc();
						},
					});
				},
			});
			d.show();
		},
	});
};

club_management_socio_desk.dialog_paquete_colonia = function (frm) {
	frappe.call({
		method: "club_management.activities.api.colonia_temporada.list_colonias_temporada_desk",
		callback(r_col) {
			const colonias = r_col.message || [];
			if (!colonias.length) {
				frappe.msgprint(__("No hay colonias de temporada habilitadas. Créela desde el catálogo de actividades."));
				return;
			}
			frappe.call({
				method: "club_management.activities.api.colonia_temporada.catalogo_paquetes_colonia_desk",
				callback(r_cat) {
					const catalogo = r_cat.message || {};
					const periodos = (catalogo.periodos || []).map((p) => p.value);
					const labels = {};
					(catalogo.periodos || []).forEach((p) => {
						labels[p.value] = p.label;
					});
					const por_periodo = catalogo.paquetes_por_periodo || {};
					const default_periodo = periodos[0];
					const d = new frappe.ui.Dialog({
						title: __("Cobrar paquete colonia"),
						fields: [
							{
								fieldname: "actividad",
								fieldtype: "Select",
								label: __("Edición"),
								options: colonias.map((c) => c.name).join("\n"),
								default: colonias[0].name,
								reqd: 1,
							},
							{
								fieldname: "periodo",
								fieldtype: "Select",
								label: __("Período"),
								options: periodos.join("\n"),
								default: default_periodo,
								reqd: 1,
								onchange() {
									const per = d.get_value("periodo");
									const paquetes = por_periodo[per] || [];
									d.set_df_property("paquete", "options", paquetes.join("\n"));
									if (paquetes.length) {
										d.set_value("paquete", paquetes[0]);
									}
									club_management_socio_desk._preview_colonia(frm, d);
								},
							},
							{
								fieldname: "paquete",
								fieldtype: "Select",
								label: __("Paquete"),
								options: (por_periodo[default_periodo] || []).join("\n"),
								default: (por_periodo[default_periodo] || [])[0],
								reqd: 1,
								onchange() {
									club_management_socio_desk._preview_colonia(frm, d);
								},
							},
							{
								fieldname: "monto",
								fieldtype: "Currency",
								label: __("Monto"),
								read_only: 1,
							},
							{
								fieldname: "detalle",
								fieldtype: "Small Text",
								label: __("Detalle"),
								read_only: 1,
							},
							{
								fieldname: "registrar_pago",
								fieldtype: "Check",
								label: __("Registrar el pago ahora"),
								default: 1,
							},
							{
								fieldname: "mode_of_payment",
								fieldtype: "Link",
								label: __("Medio de pago"),
								options: "Mode of Payment",
								default: "Cash",
								depends_on: "eval:doc.registrar_pago",
								mandatory_depends_on: "eval:doc.registrar_pago",
							},
						],
						primary_action_label: __("Generar"),
						primary_action(values) {
							frappe.call({
								method: "club_management.activities.api.colonia_temporada.cobrar_paquete_colonia_desk",
								args: {
									socio: frm.doc.name,
									actividad: values.actividad,
									periodo: values.periodo,
									paquete: values.paquete,
									registrar_pago: values.registrar_pago ? 1 : 0,
									mode_of_payment: values.mode_of_payment,
								},
								freeze: true,
								callback(res) {
									if (res.exc || !res.message) {
										return;
									}
									d.hide();
									const msg = res.message.payment_entry
										? __("Cargo {0} facturado y cobrado.", [res.message.cargo])
										: __("Cargo {0} facturado (pendiente de cobro).", [res.message.cargo]);
									frappe.show_alert({
										message: frappe.utils.escape_html(msg),
										indicator: "green",
									});
									frm.reload_doc();
								},
							});
						},
					});
					d.show();
					club_management_socio_desk._preview_colonia(frm, d);
				},
			});
		},
	});
};

club_management_socio_desk._preview_colonia = function (frm, d) {
	const actividad = d.get_value("actividad");
	const periodo = d.get_value("periodo");
	const paquete = d.get_value("paquete");
	if (!actividad || !periodo || !paquete) {
		return;
	}
	frappe.call({
		method: "club_management.activities.api.colonia_temporada.preview_paquete_colonia_desk",
		args: { socio: frm.doc.name, actividad, periodo, paquete },
		callback(r) {
			if (r.exc || !r.message) {
				return;
			}
			const m = r.message;
			d.set_value("monto", flt(m.monto));
			let detalle = __("Tarifa de lista: {0}", [format_currency(m.monto_lista)]);
			if (m.descuento_hermanos) {
				detalle += " — " + __("aplica 10% hermanos");
			}
			d.set_value("detalle", detalle);
		},
	});
};

club_management_socio_desk.dialog_convertir_no_socio = function (frm) {
	frappe.prompt(
		[
			{
				fieldname: "categoria",
				fieldtype: "Select",
				label: __("Categoría de socio"),
				options: ["Activo", "Menor", "2° Hermano", "3° Hermano", "Adherente", "Jubilado"].join("\n"),
				default: "Activo",
				reqd: 1,
				description: __(
					"Asigna el próximo número de socio y conserva facturas e inscripciones. El gimnasio pasa al arancel Socio."
				),
			},
		],
		(values) => {
			frappe.call({
				method: "club_management.members.api.gimnasio_desk.convertir_no_socio_a_socio_desk",
				args: { socio: frm.doc.name, categoria: values.categoria },
				freeze: true,
				callback(r) {
					if (!r.exc && r.message && r.message.socio) {
						frappe.set_route("Form", "Socio", r.message.socio);
					}
				},
			});
		},
		__("Convertir practicante en socio"),
		__("Convertir")
	);
};

club_management_socio_desk._vigencia_indicator = function (label) {
	const map = {
		Vigente: "green",
		Pendiente: "blue",
		Vencida: "grey",
		Cancelada: "red",
	};
	return map[label] || "orange";
};

club_management_socio_desk.render_becas = function (frm) {
	if (!frm.fields_dict.actividad || frm.is_new()) {
		return;
	}

	const $section = frm.fields_dict.actividad.$wrapper.closest(".form-section");
	let $panel = $section.find(".club-becas-panel");
	if (!$panel.length) {
		$panel = $('<div class="club-becas-panel" style="margin-top: 1rem;"></div>');
		const $inscripciones = $section.find(".club-inscripciones-panel");
		if ($inscripciones.length) {
			$inscripciones.after($panel);
		} else {
			frm.fields_dict.actividad.$wrapper.after($panel);
		}
	}

	$panel.html(`<p class="text-muted small">${__("Cargando becas…")}</p>`);

	frappe.call({
		method: "club_management.members.api.socio_operaciones_desk.list_becas_socio",
		args: { socio: frm.doc.name },
		callback(r) {
			if (r.exc) {
				$panel.empty();
				return;
			}
			const rows = r.message || [];
			if (!rows.length) {
				$panel.html(
					`<div class="text-muted small">${__("Sin becas asignadas.")}</div>`
				);
				return;
			}

			const $title = $(`<h6 class="mb-2">${__("Becas asignadas")}</h6>`);
			const $table = $(`
				<table class="table table-bordered table-sm club-becas-table">
					<thead>
						<tr>
							<th>${__("Tipo")}</th>
							<th>${__("Cuota %")}</th>
							<th>${__("Arancel %")}</th>
							<th>${__("Desde")}</th>
							<th>${__("Hasta")}</th>
							<th>${__("Estado")}</th>
							<th>${__("Vigencia")}</th>
							<th></th>
						</tr>
					</thead>
					<tbody></tbody>
				</table>
			`);
			const $tbody = $table.find("tbody");

			rows.forEach((row) => {
				const vigencia = frappe.utils.escape_html(row.vigencia_label || "");
				const indicator = club_management_socio_desk._vigencia_indicator(row.vigencia_label);
				const cuota =
					row.tipo_beca === "Total" || row.tipo_beca === "Parcial Exime Cuota"
						? "100"
						: String(row.pct_cuota_social ?? 0);
				const arancel =
					row.tipo_beca === "Total" || row.tipo_beca === "Parcial Exime Arancel"
						? "100"
						: String(row.pct_arancel ?? 0);
				const $tr = $(`
					<tr data-beca="${frappe.utils.escape_html(row.name)}">
						<td>${frappe.utils.escape_html(row.tipo_beca || "")}</td>
						<td>${frappe.utils.escape_html(cuota)}</td>
						<td>${frappe.utils.escape_html(arancel)}</td>
						<td>${frappe.datetime.str_to_user(row.fecha_desde) || ""}</td>
						<td>${frappe.datetime.str_to_user(row.fecha_hasta) || ""}</td>
						<td>${frappe.utils.escape_html(row.estado || "")}</td>
						<td><span class="indicator-pill ${indicator} filterable">${vigencia}</span></td>
						<td class="text-right"></td>
					</tr>
				`);
				const $btn = $(`<button type="button" class="btn btn-xs btn-default">${__("Ver")}</button>`);
				$btn.on("click", () => frappe.set_route("Form", "Beca Socio", row.name));
				$tr.find("td:last").append($btn);
				$tbody.append($tr);
			});

			$panel.empty().append($title, $table);
		},
	});
};

club_management_socio_desk.render_bonificaciones_activas = function (frm) {
	if (!frm.fields_dict.actividad || frm.is_new()) {
		return;
	}

	const $section = frm.fields_dict.actividad.$wrapper.closest(".form-section");
	let $panel = $section.find(".club-bonificaciones-activas-panel");
	if (!$panel.length) {
		$panel = $('<div class="club-bonificaciones-activas-panel" style="margin-top: 1rem;"></div>');
		const $becas = $section.find(".club-becas-panel");
		const $inscripciones = $section.find(".club-inscripciones-panel");
		if ($becas.length) {
			$becas.before($panel);
		} else if ($inscripciones.length) {
			$inscripciones.after($panel);
		} else {
			frm.fields_dict.actividad.$wrapper.after($panel);
		}
	}

	$panel.html(`<p class="text-muted small">${__("Cargando bonificaciones…")}</p>`);

	frappe.call({
		method: "club_management.members.api.socio_operaciones_desk.list_bonificaciones_activas_socio",
		args: { socio: frm.doc.name },
		callback(r) {
			if (r.exc) {
				$panel.empty();
				return;
			}
			const rows = r.message || [];
			const $title = $(`<h6 class="mb-2">${__("Bonificaciones activas")}</h6>`);
			if (!rows.length) {
				$panel
					.empty()
					.append(
						$title,
						$(`<div class="text-muted small">${__("Sin bonificaciones activas.")}</div>`)
					);
				return;
			}

			const esc = frappe.utils.escape_html;
			const $table = $(`
				<table class="table table-bordered table-sm club-bonificaciones-activas-table">
					<thead>
						<tr>
							<th>${__("Tipo")}</th>
							<th>${__("Descuento")}</th>
							<th>${__("Alcance")}</th>
							<th>${__("Vigencia / Período")}</th>
							<th>${__("Motivo")}</th>
							<th></th>
						</tr>
					</thead>
					<tbody></tbody>
				</table>
			`);
			const $tbody = $table.find("tbody");

			rows.forEach((row) => {
				const $tr = $(`
					<tr>
						<td>${esc(row.tipo || "")}</td>
						<td>${esc(row.descuento || "")}</td>
						<td>${esc(row.alcance || "")}</td>
						<td>${esc(row.vigencia || "")}</td>
						<td>${esc(row.motivo || "")}</td>
						<td class="text-right text-nowrap"></td>
					</tr>
				`);
				const $ver = $(`<button type="button" class="btn btn-xs btn-default">${__("Ver")}</button>`);
				$ver.on("click", () => frappe.set_route("Form", row.doctype, row.name));
				const $cancelar = $(
					`<button type="button" class="btn btn-xs btn-danger ml-1">${__("Cancelar")}</button>`
				);
				$cancelar.on("click", () =>
					club_management_socio_desk.cancelar_bonificacion(frm, row)
				);
				$tr.find("td:last").append($ver, $cancelar);
				$tbody.append($tr);
			});

			$panel.empty().append($title, $table);
		},
	});
};

club_management_socio_desk.cancelar_bonificacion = function (frm, row) {
	const esc = frappe.utils.escape_html;
	let mensaje = __("¿Cancelar {0} ({1})? Solo afecta la deuda que se genere de ahora en adelante.", [
		esc(row.tipo || ""),
		esc(row.descuento || ""),
	]);
	if (row.doctype === "Bonificacion Arancel") {
		mensaje +=
			"<br><br>" +
			__(
				"Se cancelarán notas de crédito de bonificación pendientes sobre facturas aún no cobradas. Si el cobro ya está cerrado, la nota de crédito no se toca."
			);
	}
	frappe.confirm(mensaje, () => {
		frappe.call({
			method: "club_management.members.api.socio_operaciones_desk.cancelar_bonificacion_socio",
			args: { doctype: row.doctype, name: row.name, socio: frm.doc.name },
			freeze: true,
			callback(r) {
				if (r.exc) {
					return;
				}
				frappe.show_alert({ message: __("Bonificación cancelada"), indicator: "green" });
				club_management_socio_desk.render_bonificaciones_activas(frm);
				club_management_socio_desk.render_becas(frm);
			},
		});
	});
};

club_management_socio_desk.generar_cargo = function (frm) {
	const first_of_month = frappe.datetime.month_start(frappe.datetime.get_today());
	const d = new frappe.ui.Dialog({
		title: __("Generar cargo"),
		fields: [
			{
				fieldname: "reference_date",
				fieldtype: "Date",
				label: __("Período (día 1 del mes)"),
				default: first_of_month,
				reqd: 1,
				description: __(
					"Elegí el mes a facturar (deuda histórica o mes corriente). Usa precios vigentes al emitir."
				),
			},
		],
		primary_action_label: __("Generar"),
		primary_action(values) {
			d.hide();
			frappe.call({
				method: "club_management.members.api.cobranza_desk.generar_cargo",
				args: {
					socio: frm.doc.name,
					incluir_actividades: 1,
					reference_date: values.reference_date,
				},
				freeze: true,
				callback(r) {
					if (!r.exc && r.message) {
						const invoices = r.message.sales_invoices || [r.message.sales_invoice];
						frappe.msgprint(
							__("Facturas {0} — saldo {1}", [
								(invoices || []).filter(Boolean).join(", "),
								frappe.format(r.message.saldo_deuda, { fieldtype: "Currency" }),
							])
						);
						frm.reload_doc();
					}
				},
			});
		},
	});
	d.show();
};

club_management_socio_desk.dialog_cancelar_factura_impaga = function (frm) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_facturas_impagas_cancelables",
		args: { socio: frm.doc.name },
		freeze: true,
		callback(r) {
			if (r.exc) return;
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No hay facturas totalmente impagas para cancelar."));
				return;
			}
			const labels = rows.map((row) => {
				const monto = frappe.format(row.grand_total, { fieldtype: "Currency" });
				return `${row.name} — ${monto}`;
			});
			const pick_and_confirm = (invoice_name) => {
				frappe.confirm(
					__(
						"¿Cancelar la factura {0}? Luego podrá Generar cargo de nuevo con los datos corregidos.",
						[invoice_name]
					),
					() => club_management_socio_desk.ejecutar_cancelar_factura_impaga(frm, invoice_name)
				);
			};
			if (rows.length === 1) {
				pick_and_confirm(rows[0].name);
				return;
			}
			frappe.prompt(
				[
					{
						fieldname: "sales_invoice",
						fieldtype: "Select",
						label: __("Factura impaga"),
						options: labels.join("\n"),
						reqd: 1,
					},
				],
				(values) => {
					const invoice = (values.sales_invoice || "").split(" — ")[0].trim();
					pick_and_confirm(invoice);
				},
				__("Cancelar factura impaga"),
				__("Continuar")
			);
		},
	});
};

club_management_socio_desk.ejecutar_cancelar_factura_impaga = function (frm, sales_invoice) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.cancelar_factura_venta",
		args: { socio: frm.doc.name, sales_invoice },
		freeze: true,
		callback(r) {
			if (!r.exc && r.message) {
				frappe.show_alert({
					message: __("Factura cancelada: {0}", [sales_invoice]),
					indicator: "green",
				});
				frm.reload_doc();
			}
		},
	});
};

club_management_socio_desk.dialog_registrar_cobro = function (frm) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_facturas_pendientes",
		args: { socio: frm.doc.name },
		freeze: true,
		callback(r) {
			if (r.exc) return;
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No hay facturas pendientes para este socio."));
				return;
			}
			club_management_socio_desk.prompt_cobro_multi_factura(frm, rows);
		},
	});
};

club_management_socio_desk._fmt_money = function (valor) {
	const n = flt(valor);
	if (typeof format_currency === "function") {
		return format_currency(n);
	}
	return String(n);
};

club_management_socio_desk.prompt_cobro_multi_factura = function (frm, rows) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_modos_pago_cobranza",
		callback(r) {
			if (r.exc) return;
			const modos = r.message || [];
			const labelToValue = {};
			const mode_options = modos
				.map((row) => {
					labelToValue[row.label] = row.value;
					return row.label;
				})
				.join("\n");
			const rowsByName = {};
			rows.forEach((row) => {
				rowsByName[row.name] = row;
			});
			const total = rows.reduce((acc, row) => acc + flt(row.outstanding_amount), 0);
			const invoice_options = rows.map((row) => {
				const saldo = frappe.format(row.outstanding_amount, { fieldtype: "Currency" });
				const concepto = row.concepto || row.name;
				const periodo = row.periodo_cobro ? `${row.periodo_cobro} · ` : "";
				return {
					label: `${periodo}${concepto} — ${row.name} — ${saldo}`,
					value: row.name,
					checked: true,
				};
			});
			const d = new frappe.ui.Dialog({
				title: __("Registrar cobro"),
				fields: [
					{
						fieldname: "posting_date",
						fieldtype: "Date",
						label: __("Fecha de cobro"),
						default: frappe.datetime.get_today(),
						reqd: 1,
					},
					{
						fieldname: "sales_invoices",
						fieldtype: "MultiCheck",
						label: __("Facturas a cobrar"),
						options: invoice_options,
						sort_options: false,
						select_all: true,
						reqd: 1,
					},
					{
						fieldname: "mora_resumen",
						fieldtype: "HTML",
						options: `<p class="text-muted small">${__("Calculando total con mora…")}</p>`,
					},
					{
						fieldname: "mode_1",
						fieldtype: "Select",
						label: __("Medio de pago"),
						options: mode_options,
						default: modos[0]?.label,
						reqd: 1,
					},
					{
						fieldname: "amount_1",
						fieldtype: "Currency",
						label: __("Monto medio 1"),
						default: total,
						reqd: 1,
					},
					{
						fieldname: "mode_2",
						fieldtype: "Select",
						label: __("Segundo medio (opcional)"),
						options: "\n" + mode_options,
						description: __("Para pago mixto (efectivo + transferencia, etc.)"),
					},
					{
						fieldname: "amount_2",
						fieldtype: "Currency",
						label: __("Monto medio 2"),
						default: 0,
					},
				],
				primary_action_label: __("Confirmar"),
				primary_action(values) {
					const selected = values.sales_invoices || [];
					if (!selected.length) {
						frappe.msgprint(__("Seleccioná al menos una factura."));
						return;
					}
					frappe.call({
						method: "club_management.members.api.cobranza_desk.preview_mora_al_cobro",
						args: {
							socio: frm.doc.name,
							sales_invoices: selected,
							posting_date: values.posting_date,
						},
						freeze: true,
						callback(preview_res) {
							if (preview_res.exc || !preview_res.message) {
								return;
							}
							const total_sel = flt(preview_res.message.total_exigido);
							club_management_socio_desk._aplicar_preview_mora(d, preview_res.message, rowsByName);

							const m1 = labelToValue[values.mode_1] || "Cash";
							let a2 = flt(values.amount_2);
							let a1 = flt(values.amount_1);
							// Un solo medio: forzar monto = total con mora (evita desfasaje por preview viejo).
							if (a2 <= 0) {
								a1 = total_sel;
								d.set_value("amount_1", a1);
							}

							const medios = [];
							if (a1 > 0) {
								medios.push({ mode_of_payment: m1, amount: a1 });
							}
							if (a2 > 0) {
								const m2 = labelToValue[values.mode_2];
								if (!m2) {
									frappe.msgprint(__("Elegí el segundo medio de pago."));
									return;
								}
								medios.push({ mode_of_payment: m2, amount: a2 });
							}
							if (!medios.length) {
								frappe.msgprint(__("Indicá al menos un medio con monto."));
								return;
							}
							const sum_medios = medios.reduce((acc, row) => acc + flt(row.amount), 0);
							if (Math.abs(sum_medios - total_sel) > 0.005) {
								frappe.msgprint(
									__(
										"La suma de medios ({0}) debe coincidir con el total a cobrar con mora ({1}).",
										[format_currency(sum_medios), format_currency(total_sel)]
									)
								);
								d.set_value("amount_1", Math.max(0, total_sel - a2));
								return;
							}
							d.hide();
							club_management_socio_desk.ejecutar_registrar_cobro_compuesto(
								frm,
								selected,
								medios,
								values.posting_date
							);
						},
					});
				},
			});

			let refresh_timer = null;
			const refresh_mora = () => {
				if (refresh_timer) {
					clearTimeout(refresh_timer);
				}
				refresh_timer = setTimeout(() => {
					const selected = d.get_value("sales_invoices") || [];
					if (!selected.length) {
						if (d.fields_dict.mora_resumen) {
							d.fields_dict.mora_resumen.$wrapper.html(
								`<p class="text-muted small">${__("Seleccioná al menos una factura.")}</p>`
							);
						}
						d.set_value("amount_1", 0);
						d.set_value("amount_2", 0);
						return;
					}
					frappe.call({
						method: "club_management.members.api.cobranza_desk.preview_mora_al_cobro",
						args: {
							socio: frm.doc.name,
							sales_invoices: selected,
							posting_date: d.get_value("posting_date"),
						},
						callback(preview_res) {
							if (preview_res.exc || !preview_res.message) {
								return;
							}
							club_management_socio_desk._aplicar_preview_mora(
								d,
								preview_res.message,
								rowsByName
							);
						},
					});
				}, 150);
			};

			// MultiCheck usa df.on_change (no onchange).
			d.fields_dict.sales_invoices.df.on_change = refresh_mora;
			d.fields_dict.posting_date.df.onchange = refresh_mora;
			d.fields_dict.amount_2.df.onchange = () => {
				const preview_total = flt(d._last_total_exigido);
				if (preview_total <= 0) {
					return;
				}
				const a2 = flt(d.get_value("amount_2"));
				d.set_value("amount_1", Math.max(0, flt(preview_total - a2, 2)));
			};
			d.show();
			refresh_mora();
		},
	});
};

club_management_socio_desk._aplicar_preview_mora = function (dialog, preview, rowsByName) {
	club_management_socio_desk._pintar_resumen_mora(dialog, preview);
	club_management_socio_desk._actualizar_labels_facturas_mora(dialog, preview, rowsByName || {});
	const total = flt(preview.total_exigido);
	dialog._last_total_exigido = total;
	const a2 = flt(dialog.get_value("amount_2"));
	dialog.set_value("amount_1", Math.max(0, flt(total - a2, 2)));
	if (a2 > total) {
		dialog.set_value("amount_2", 0);
		dialog.set_value("amount_1", total);
	}
};

club_management_socio_desk._actualizar_labels_facturas_mora = function (dialog, preview, rowsByName) {
	const control = dialog.fields_dict.sales_invoices;
	if (!control || !control.options) {
		return;
	}
	const by_invoice = {};
	(preview.detalle || []).forEach((row) => {
		by_invoice[row.invoice] = row;
	});
	control.options.forEach((opt) => {
		const base = rowsByName[opt.value] || {};
		const info = by_invoice[opt.value];
		const concepto = (info && info.concepto) || base.concepto || opt.value;
		const periodo = (info && info.periodo) || base.periodo_cobro || "";
		const monto = info ? flt(info.monto_exigido) : flt(base.outstanding_amount);
		const monto_txt = club_management_socio_desk._fmt_money(monto);
		const mora_txt =
			info && info.aplica_mora
				? ` · ${__("con mora")} (+${club_management_socio_desk._fmt_money(info.monto_ajuste)})`
				: "";
		const bonif_txt =
			info && info.aplica_bonificacion
				? ` · ${__("bonif.")} (−${club_management_socio_desk._fmt_money(info.monto_bonificacion)})`
				: "";
		const periodo_txt = periodo ? `${periodo} · ` : "";
		opt.label = `${periodo_txt}${concepto} — ${opt.value} — ${monto_txt}${mora_txt}${bonif_txt}`;
		if (opt.$checkbox) {
			opt.$checkbox.find(".label-area").text(opt.label);
		}
	});
};

club_management_socio_desk._pintar_resumen_mora = function (dialog, preview) {
	const detalle = preview.detalle || [];
	const total = flt(preview.total_exigido);
	const ajustes = flt(preview.total_ajustes);
	const bonif = flt(preview.total_bonificacion);
	let html = `<div class="small" style="margin: 0.5rem 0;">`;
	html += `<p style="margin-bottom:0.4rem;"><b>${__("Total a cobrar")}:</b> ${frappe.utils.escape_html(
		club_management_socio_desk._fmt_money(total)
	)}`;
	if (ajustes > 0) {
		html += ` <span class="text-danger" style="white-space:nowrap;">(+${frappe.utils.escape_html(
			club_management_socio_desk._fmt_money(ajustes)
		)} ${__("mora")})</span>`;
	}
	if (bonif > 0) {
		html += ` <span class="text-success" style="white-space:nowrap;">(−${frappe.utils.escape_html(
			club_management_socio_desk._fmt_money(bonif)
		)} ${__("bonificación")})</span>`;
	}
	html += `</p><ul style="margin:0;padding-left:1.2rem;">`;
	detalle.forEach((row) => {
		const periodo = frappe.utils.escape_html(row.periodo || "—");
		const concepto = frappe.utils.escape_html(row.concepto || row.invoice || "");
		const exigido = frappe.utils.escape_html(club_management_socio_desk._fmt_money(row.monto_exigido));
		let extra = "";
		if (row.aplica_mora && row.composicion) {
			extra += `<br/><span class="text-muted">${frappe.utils.escape_html(row.composicion)}</span>`;
		}
		if (row.aplica_bonificacion && flt(row.monto_bonificacion) > 0) {
			const motivos = (row.bonificacion_motivos || []).join("; ") || "";
			extra += `<br/><span class="text-success">${__(
				"Bonificación arancel"
			)}: −${frappe.utils.escape_html(
				club_management_socio_desk._fmt_money(row.monto_bonificacion)
			)}${motivos ? ` — ${frappe.utils.escape_html(motivos)}` : ""}</span>`;
		}
		html += `<li><b>${periodo}</b> ${concepto}: ${exigido}${extra}</li>`;
	});
	html += `</ul></div>`;
	if (dialog.fields_dict.mora_resumen) {
		dialog.fields_dict.mora_resumen.$wrapper.html(html);
	}
};

club_management_socio_desk.ejecutar_registrar_cobro_compuesto = function (
	frm,
	sales_invoices,
	medios,
	posting_date
) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.registrar_cobro_compuesto",
		args: {
			socio: frm.doc.name,
			sales_invoices,
			medios,
			posting_date,
		},
		freeze: true,
		callback(res) {
			if (!res.exc && res.message) {
				const pes = res.message.payment_entries || [res.message.payment_entry];
				frappe.show_alert({
					message: __("Cobro registrado: {0}", [(pes || []).filter(Boolean).join(", ")]),
					indicator: "green",
				});
				const recibos = res.message.recibos || (res.message.recibo ? [res.message.recibo] : []);
				(recibos || []).forEach((recibo) => {
					if (recibo && club_management_recibo_pago?.imprimir_despues_cobro) {
						club_management_recibo_pago.imprimir_despues_cobro(recibo);
					}
				});
				frm.reload_doc();
			}
		},
	});
};

club_management_socio_desk.prompt_modo_y_registrar_cobro = function (frm, invoice_row) {
	club_management_socio_desk.prompt_cobro_multi_factura(frm, [invoice_row]);
};

club_management_socio_desk.ejecutar_registrar_cobro = function (
	frm,
	invoice_row,
	mode_of_payment,
	posting_date
) {
	club_management_socio_desk.ejecutar_registrar_cobro_compuesto(
		frm,
		[invoice_row.name],
		[{ mode_of_payment, amount: flt(invoice_row.outstanding_amount) }],
		posting_date
	);
};

club_management_socio_desk.confirmar_registrar_cobro = function (frm, invoice_row) {
	club_management_socio_desk.prompt_modo_y_registrar_cobro(frm, invoice_row);
};

club_management_socio_desk.render_inscripciones = function (frm) {
	if (!frm.fields_dict.actividad || frm.is_new()) {
		return;
	}

	let $panel = frm.fields_dict.actividad.$wrapper
		.closest(".form-section")
		.find(".club-inscripciones-panel");
	if (!$panel.length) {
		$panel = $('<div class="club-inscripciones-panel" style="margin-top: 1rem;"></div>');
		frm.fields_dict.actividad.$wrapper.after($panel);
	}

	$panel.html(`<p class="text-muted small">${__("Cargando inscripciones…")}</p>`);

	frappe.call({
		method: "club_management.members.api.socio_operaciones_desk.list_inscripciones_socio",
		args: { socio: frm.doc.name },
		callback(r) {
			if (r.exc) {
				$panel.empty();
				return;
			}
			const rows = r.message || [];
			if (!rows.length) {
				$panel.html(
					`<div class="text-muted small">${__("Sin inscripciones activas.")}</div>`
				);
				return;
			}

			const $title = $(`<h6 class="mb-2">${__("Inscripciones activas")}</h6>`);
			const $table = $(`
				<table class="table table-bordered table-sm club-inscripciones-table">
					<thead>
						<tr>
							<th>${__("Actividad")}</th>
							<th>${__("Grupo")}</th>
							<th>${__("Equipo")}</th>
							<th>${__("Fecha")}</th>
							<th>${__("Arancel")}</th>
							<th></th>
						</tr>
					</thead>
					<tbody></tbody>
				</table>
			`);
			const $tbody = $table.find("tbody");

			rows.forEach((row) => {
				const monto_label = row.monto
					? frappe.format(row.monto, { fieldtype: "Currency" })
					: __("Sin arancel");
				const arancel_label = row.item_arancel
					? `${frappe.utils.escape_html(row.item_arancel)} (${monto_label})`
					: monto_label;
				const $tr = $(`
					<tr data-inscripcion="${frappe.utils.escape_html(row.name)}">
						<td>${frappe.utils.escape_html(row.actividad || "")}</td>
						<td>${frappe.utils.escape_html(row.grupo_actividad || "")}</td>
						<td>${frappe.utils.escape_html(row.equipo_actividad || "")}</td>
						<td>${frappe.datetime.str_to_user(row.fecha_inscripcion) || ""}</td>
						<td>${arancel_label}</td>
						<td class="text-right"></td>
					</tr>
				`);
				const $btn = $(`<button type="button" class="btn btn-xs btn-danger">${__("Dar de baja")}</button>`);
				$btn.on("click", () =>
					club_management_socio_desk.confirm_baja_inscripcion(frm, row.name)
				);
				$tr.find("td:last").append($btn);
				$tbody.append($tr);
			});

			$panel.empty().append($title, $table);
		},
	});
};

club_management_socio_desk.confirm_baja_inscripcion = function (frm, inscripcion_name) {
	frappe.confirm(
		__("¿Dar de baja la inscripción {0}?", [inscripcion_name]),
		() => {
			frappe.prompt(
				[
					{
						fieldname: "motivo",
						fieldtype: "Small Text",
						label: __("Motivo"),
					},
				],
				(values) => {
					frappe.call({
						method: "club_management.members.api.socio_operaciones_desk.baja_inscripcion",
						args: {
							inscripcion: inscripcion_name,
							motivo: values.motivo || null,
						},
						freeze: true,
						callback(r) {
							if (!r.exc) {
								frappe.show_alert({
									message: __("Inscripción dada de baja"),
									indicator: "green",
								});
								frm.reload_doc();
							}
						},
					});
				},
				__("Dar de baja inscripción"),
				__("Confirmar")
			);
		}
	);
};

club_management_socio_desk.actualizar_saldo = function (frm) {
	frappe.call({
		method: "club_management.members.api.cobranza_desk.actualizar_saldo_deuda",
		args: { socio: frm.doc.name },
		freeze: true,
		callback(r) {
			if (!r.exc) {
				frm.reload_doc();
			}
		},
	});
};

club_management_socio_desk.render_deuda_pendiente = function (frm) {
	if (!frm.fields_dict.saldo_deuda || frm.is_new()) {
		return;
	}

	let $panel = frm.fields_dict.saldo_deuda.$wrapper
		.closest(".form-section")
		.find(".club-deuda-pendiente-panel");
	if (!$panel.length) {
		$panel = $(
			'<div class="club-deuda-pendiente-panel" style="margin: 1rem 0; clear: both;"></div>'
		);
		frm.fields_dict.saldo_deuda.$wrapper.after($panel);
	}

	$panel.html(`<p class="text-muted small">${__("Cargando deuda pendiente…")}</p>`);

	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_detalle_deuda",
		args: { socio: frm.doc.name },
		callback(r) {
			if (r.exc) {
				$panel.html(
					`<div class="text-danger small">${__("No se pudo cargar el detalle de deuda.")}</div>`
				);
				return;
			}
			const data = r.message || {};
			const facturas = data.facturas || [];
			const cargos = data.cargos_pendientes || [];
			const saldo = flt(data.saldo_deuda);

			if (!saldo && !facturas.length && !cargos.length) {
				$panel.html(
					`<div class="text-muted small">${__("Sin deuda pendiente.")}</div>`
				);
				return;
			}

			const saldo_label = frappe.format(saldo, { fieldtype: "Currency" });
			const $title = $(`<h6 class="mb-2">${__("Detalle de deuda")} — ${saldo_label}</h6>`);
			const $table = $(`
				<table class="table table-bordered table-sm club-deuda-pendiente-table">
					<thead>
						<tr>
							<th>${__("Concepto")}</th>
							<th>${__("Período")}</th>
							<th>${__("Tipo")}</th>
							<th>${__("Monto")}</th>
							<th></th>
						</tr>
					</thead>
					<tbody></tbody>
				</table>
			`);
			const $tbody = $table.find("tbody");

			facturas.forEach((factura) => {
				const lineas = factura.lineas || [];
				const periodo = frappe.utils.escape_html(factura.periodo_cobro || "—");
				if (!lineas.length) {
					const monto = frappe.format(factura.outstanding_amount, { fieldtype: "Currency" });
					$tbody.append(`
						<tr>
							<td>${frappe.utils.escape_html(factura.name)}</td>
							<td>${periodo}</td>
							<td>${__("Factura")}</td>
							<td>${monto}</td>
							<td></td>
						</tr>
					`);
					return;
				}
				lineas.forEach((linea, idx) => {
					const monto = frappe.format(linea.monto, { fieldtype: "Currency" });
					const concepto =
						idx === 0
							? `${frappe.utils.escape_html(factura.name)} — ${frappe.utils.escape_html(linea.concepto)}`
							: frappe.utils.escape_html(linea.concepto);
					$tbody.append(`
						<tr>
							<td>${concepto}</td>
							<td>${idx === 0 ? periodo : ""}</td>
							<td>${__("Factura")}</td>
							<td>${monto}</td>
							<td></td>
						</tr>
					`);
				});
			});

			cargos.forEach((cargo) => {
				const monto = frappe.format(cargo.monto, { fieldtype: "Currency" });
				const es_recurrente = cargo.modo_cobro === "Recurrente";
				const tipo = es_recurrente
					? __("Cargo extra recurrente (sin factura de este mes)")
					: __("Cargo extra único sin facturar");
				const $tr = $(`
					<tr>
						<td>${frappe.utils.escape_html(cargo.titulo || cargo.name)}</td>
						<td>—</td>
						<td>${tipo}</td>
						<td>${monto}</td>
					</tr>
				`);
				const $td = $("<td></td>");
				const $btn = $(
					`<button type="button" class="btn btn-xs btn-primary">${
						es_recurrente ? __("Facturar este mes") : __("Facturar")
					}</button>`
				);
				$btn.on("click", () => {
					const method = es_recurrente
						? "club_management.members.api.cargo_extra_desk.facturar_mes_corriente"
						: "club_management.members.api.cobranza_desk.facturar_cargo_socio";
					frappe.call({
						method,
						args: { cargo: cargo.name },
						freeze: true,
						callback(res) {
							if (res.exc || !res.message) return;
							frm.reload_doc();
							const invs =
								res.message.sales_invoices ||
								(res.message.sales_invoice ? [res.message.sales_invoice] : []);
							if (!invs.length) {
								frappe.msgprint(__("No se generó factura (el período ya estaba facturado)."));
								return;
							}
							frappe.confirm(__("¿Registrar cobro ahora?"), () => {
								frappe.call({
									method: "club_management.members.api.cobranza_desk.list_facturas_pendientes",
									args: { socio: frm.doc.name },
									callback(pend) {
										if (pend.exc) return;
										const wanted = new Set(invs);
										const rows = (pend.message || []).filter((row) =>
											wanted.has(row.name)
										);
										if (!rows.length) return;
										club_management_socio_desk.prompt_cobro_multi_factura(frm, rows);
									},
								});
							});
						},
					});
				});
				$td.append($btn);
				$tr.append($td);
				$tbody.append($tr);
			});

			$panel.empty().append($title, $table);
		},
	});
};

club_management_socio_desk.render_historial_pagos = function (frm) {
	if (!frm.fields_dict.saldo_deuda || frm.is_new()) {
		return;
	}

	let $panel = frm.fields_dict.saldo_deuda.$wrapper
		.closest(".form-section")
		.find(".club-historial-pagos-panel");
	if (!$panel.length) {
		$panel = $(
			'<div class="club-historial-pagos-panel" style="margin: 1rem 0; clear: both;"></div>'
		);
		const $deuda = frm.fields_dict.saldo_deuda.$wrapper
			.closest(".form-section")
			.find(".club-deuda-pendiente-panel");
		if ($deuda.length) {
			$deuda.after($panel);
		} else {
			frm.fields_dict.saldo_deuda.$wrapper.after($panel);
		}
	}

	$panel.html(`<p class="text-muted small">${__("Cargando historial de pagos…")}</p>`);

	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_historial_pagos",
		args: { socio: frm.doc.name, limit: 20 },
		callback(r) {
			if (r.exc) {
				$panel.html(
					`<div class="text-danger small">${__("No se pudo cargar el historial de pagos.")}</div>`
				);
				return;
			}
			const rows = r.message || [];
			if (!rows.length) {
				$panel.html(
					`<div class="text-muted small">${__("Sin pagos registrados.")}</div>`
				);
				return;
			}

			const $title = $(`<h6 class="mb-2">${__("Historial de pagos")}</h6>`);
			const $btn = $(
				`<button type="button" class="btn btn-xs btn-default mb-2">${__(
					"Copiar resumen"
				)}</button>`
			);
			const resumen = rows
				.map((row) => {
					const medio = row.mode_of_payment || "-";
					const concepto = row.concepto || "-";
					const periodo = row.periodo || "-";
					return `${row.posting_date} | ${medio} | ${concepto} | ${periodo} | ${row.payment_entry}`;
				})
				.join("\n");
			$btn.on("click", () => {
				frappe.utils.copy_to_clipboard(resumen);
				frappe.show_alert({ message: __("Resumen copiado"), indicator: "green" });
			});

			const $table = $(`
				<table class="table table-bordered table-sm club-historial-pagos-table">
					<thead>
						<tr>
							<th>${__("Fecha")}</th>
							<th>${__("Medio")}</th>
							<th>${__("Concepto")}</th>
							<th>${__("Período")}</th>
							<th></th>
						</tr>
					</thead>
					<tbody></tbody>
				</table>
			`);
			const $tbody = $table.find("tbody");
			rows.forEach((row) => {
				const $tr = $(`
					<tr>
						<td>${frappe.utils.escape_html(String(row.posting_date || ""))}</td>
						<td>${frappe.utils.escape_html(row.mode_of_payment || "")}</td>
						<td>${frappe.utils.escape_html(row.concepto || "")}</td>
						<td>${frappe.utils.escape_html(row.periodo || "")}</td>
						<td class="text-right" style="white-space:nowrap;"></td>
					</tr>
				`);
				const $acciones = $tr.find("td").last();
				const $detalleBtn = $(
					`<button type="button" class="btn btn-xs btn-default">${__("Ver detalle")}</button>`
				);
				$detalleBtn.on("click", () => {
					club_management_socio_desk.show_historial_pago_detalle(row);
				});
				const $imprimirBtn = $(
					`<button type="button" class="btn btn-xs btn-primary ml-1">${__(
						"Imprimir ticket"
					)}</button>`
				);
				$imprimirBtn.on("click", () => {
					club_management_socio_desk.imprimir_ticket_historial(row.payment_entry);
				});
				const $corrBtn = $(
					`<button type="button" class="btn btn-xs btn-default ml-1">${__(
						"Corregir medio"
					)}</button>`
				);
				$corrBtn.on("click", () => {
					club_management_socio_desk.corregir_medio_pago_historial(frm, row);
				});
				$acciones.append($detalleBtn, $imprimirBtn, $corrBtn);
				if (
					frappe.user.has_role("Secretaria") ||
					frappe.user.has_role("System Manager")
				) {
					const $cancelBtn = $(
						`<button type="button" class="btn btn-xs btn-danger ml-1">${__(
							"Cancelar pago"
						)}</button>`
					);
					$cancelBtn.on("click", () => {
						club_management_socio_desk.cancelar_pago_historial(frm, row);
					});
					$acciones.append($cancelBtn);
				}
				$tbody.append($tr);
			});
			$panel.empty().append($title, $btn, $table);
		},
	});
};

club_management_socio_desk.imprimir_ticket_historial = function (payment_entry) {
	if (!payment_entry) {
		frappe.msgprint(__("No hay Payment Entry para imprimir."));
		return;
	}
	frappe.call({
		method: "club_management.members.api.cobranza_desk.get_recibo_pago",
		args: { payment_entry },
		freeze: true,
		freeze_message: __("Preparando ticket…"),
		callback(r) {
			if (r.exc || !r.message) {
				frappe.msgprint(__("No se pudo generar el ticket del pago."));
				return;
			}
			if (club_management_recibo_pago?.imprimir) {
				club_management_recibo_pago.imprimir(r.message);
			} else {
				frappe.msgprint(__("Módulo de impresión de recibo no disponible."));
			}
		},
	});
};

club_management_socio_desk.corregir_medio_pago_historial = function (frm, row) {
	const pe = row?.payment_entry;
	if (!pe) {
		frappe.msgprint(__("No hay Payment Entry para corregir."));
		return;
	}
	const medioActual = row.mode_of_payment || "";

	frappe.call({
		method: "club_management.members.api.cobranza_desk.list_modos_pago_cobranza",
		callback(r) {
			if (r.exc) {
				frappe.msgprint(__("No se pudieron cargar los medios de pago."));
				return;
			}
			const modos = (r.message || []).filter((m) => m.value !== medioActual);
			if (!modos.length) {
				frappe.msgprint(__("No hay otro medio de pago disponible para corregir."));
				return;
			}
			const d = new frappe.ui.Dialog({
				title: __("Corregir medio de pago"),
				fields: [
					{
						fieldtype: "HTML",
						fieldname: "info",
						options: `<p class="text-muted small">${frappe.utils.escape_html(
							__("Cobro")
						)}: <strong>${frappe.utils.escape_html(pe)}</strong><br/>
						${frappe.utils.escape_html(__("Medio actual"))}: <strong>${frappe.utils.escape_html(
							medioActual || "—"
						)}</strong></p>
						<p class="text-muted small">${__(
							"Se cancela este cobro y se registra uno nuevo con el mismo monto y facturas."
						)}</p>`,
					},
					{
						fieldname: "mode_of_payment",
						fieldtype: "Select",
						label: __("Nuevo medio"),
						reqd: 1,
						options: modos.map((m) => m.value).join("\n"),
						default: modos[0].value,
					},
					{
						fieldname: "motivo",
						fieldtype: "Small Text",
						label: __("Motivo"),
						reqd: 1,
					},
				],
				primary_action_label: __("Corregir"),
				primary_action(values) {
					if (!(values.motivo || "").trim()) {
						frappe.msgprint(__("Indicá el motivo de la corrección."));
						return;
					}
					d.hide();
					frappe.call({
						method: "club_management.members.api.cobranza_desk.corregir_medio_pago",
						args: {
							payment_entry: pe,
							mode_of_payment: values.mode_of_payment,
							motivo: values.motivo,
						},
						freeze: true,
						freeze_message: __("Corrigiendo medio de pago…"),
						callback(res) {
							if (res.exc || !res.message) {
								frappe.msgprint(__("No se pudo corregir el medio de pago."));
								return;
							}
							frappe.show_alert({
								message: __("Medio de pago corregido"),
								indicator: "green",
							});
							if (frm) {
								frm.reload_doc();
							}
							const recibo = res.message.recibo;
							if (recibo && club_management_recibo_pago?.imprimir) {
								frappe.confirm(
									__("¿Imprimir el ticket con el medio corregido?"),
									() => club_management_recibo_pago.imprimir(recibo)
								);
							}
						},
					});
				},
			});
			// Mostrar etiquetas amigables en el select si Frappe no las traduce
			const $select = d.fields_dict.mode_of_payment.$input;
			if ($select && $select.length) {
				$select.empty();
				modos.forEach((m) => {
					$select.append(
						$("<option>")
							.attr("value", m.value)
							.text(m.label || m.value)
					);
				});
			}
			d.show();
		},
	});
};

club_management_socio_desk.cancelar_pago_historial = function (frm, row) {
	const pe = row?.payment_entry;
	if (!pe || !frm?.doc?.name) {
		frappe.msgprint(__("No hay Payment Entry para cancelar."));
		return;
	}
	const monto = frappe.format(row.paid_amount || 0, { fieldtype: "Currency" });
	const concepto = row.concepto || "—";
	const facturasHtml = club_management_socio_desk.facturas_imputadas_html(
		(row.detalle && row.detalle.facturas) || []
	);
	const d = new frappe.ui.Dialog({
		title: __("Cancelar pago por mala imputación"),
		size: "large",
		fields: [
			{
				fieldtype: "HTML",
				fieldname: "info",
				options: `<p class="text-muted small">${frappe.utils.escape_html(
					__("Cobro")
				)}: <strong>${frappe.utils.escape_html(pe)}</strong><br/>
				${frappe.utils.escape_html(__("Concepto"))}: ${frappe.utils.escape_html(concepto)}<br/>
				${frappe.utils.escape_html(__("Importe"))}: <strong>${monto}</strong></p>
				<p class="text-muted small mb-2">${__(
					"Se anula este cobro. Estas facturas vuelven a quedar con saldo. No se registra un cobro nuevo."
				)}</p>
				${facturasHtml}`,
			},
			{
				fieldname: "motivo",
				fieldtype: "Small Text",
				label: __("Motivo"),
				reqd: 1,
				description: __("Por ejemplo: mala imputación de concepto o de socio."),
			},
		],
		primary_action_label: __("Cancelar pago"),
		primary_action(values) {
			if (!(values.motivo || "").trim()) {
				frappe.msgprint(__("Indicá el motivo de la cancelación."));
				return;
			}
			d.hide();
			frappe.call({
				method: "club_management.members.api.cobranza_desk.cancelar_pago",
				args: {
					payment_entry: pe,
					socio: frm.doc.name,
					motivo: values.motivo,
				},
				freeze: true,
				freeze_message: __("Cancelando pago…"),
				callback(res) {
					if (res.exc || !res.message) {
						frappe.msgprint(__("No se pudo cancelar el pago."));
						return;
					}
					frappe.show_alert({
						message: __("Pago cancelado. Las facturas volvieron a quedar pendientes."),
						indicator: "green",
					});
					frm.reload_doc();
				},
			});
		},
	});
	d.show();
};

club_management_socio_desk.facturas_imputadas_html = function (facturas) {
	const rows = facturas || [];
	if (!rows.length) {
		return `<p class="text-muted">${__("Sin facturas asociadas.")}</p>`;
	}
	const rowsHtml = rows
		.map((f) => {
			const alloc = frappe.format(f.allocated_amount || 0, { fieldtype: "Currency" });
			const total = frappe.format(f.grand_total || 0, { fieldtype: "Currency" });
			const label = f.es_mora ? ` <span class="badge badge-warning">${__("Mora")}</span>` : "";
			return `<tr>
				<td><a href="/app/sales-invoice/${encodeURIComponent(f.name)}">${frappe.utils.escape_html(
					f.name
				)}</a>${label}</td>
				<td>${frappe.utils.escape_html(f.periodo_cobro || "—")}</td>
				<td>${frappe.utils.escape_html(f.concepto || "")}</td>
				<td>${total}</td>
				<td>${alloc}</td>
			</tr>`;
		})
		.join("");
	return `
		<table class="table table-bordered table-sm">
			<thead>
				<tr>
					<th>${__("Factura")}</th>
					<th>${__("Período")}</th>
					<th>${__("Concepto")}</th>
					<th>${__("Total")}</th>
					<th>${__("Imputado")}</th>
				</tr>
			</thead>
			<tbody>${rowsHtml}</tbody>
		</table>`;
};

club_management_socio_desk.show_historial_pago_detalle = function (row) {
	const detalle = row.detalle || {};
	const facturas = detalle.facturas || [];
	const pe = detalle.payment_entry || row.payment_entry || "";
	const monto = frappe.format(detalle.paid_amount || row.paid_amount || 0, {
		fieldtype: "Currency",
	});
	const facturasHtml = club_management_socio_desk.facturas_imputadas_html(facturas);

	const d = new frappe.ui.Dialog({
		title: __("Detalle del pago"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "body" }],
	});
	d.fields_dict.body.$wrapper.html(`
		<p class="mb-2">
			<strong>${__("Pago")}:</strong>
			<a href="/app/payment-entry/${encodeURIComponent(pe)}">${frappe.utils.escape_html(pe)}</a>
			&nbsp;·&nbsp; ${frappe.utils.escape_html(String(detalle.posting_date || row.posting_date || ""))}
			&nbsp;·&nbsp; ${frappe.utils.escape_html(detalle.mode_of_payment || row.mode_of_payment || "")}
			&nbsp;·&nbsp; ${monto}
		</p>
		${facturasHtml}
	`);
	d.set_primary_action(__("Imprimir ticket"), () => {
		club_management_socio_desk.imprimir_ticket_historial(pe);
	});
	d.show();
};
