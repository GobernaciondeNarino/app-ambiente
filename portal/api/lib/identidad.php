<?php
/**
 * Identidad del sitio: logotipo (el institucional o uno propio), mostrar u ocultar el logotipo y
 * mostrar u ocultar el pie institucional. Misma lógica y mismo contrato que
 * api/app/services/identidad.py y api/app/routers/identidad.py.
 *
 *   GET    /api/config                      → «identidad» (pública)
 *   GET    /api/identidad/logo              → logotipo propio (404 si no hay)
 *   GET    /api/admin/identidad             → ajustes (administrador)
 *   PUT    /api/admin/identidad             → {mostrar_logo, mostrar_pie, logo_alt}
 *   POST   /api/admin/identidad/logo        → multipart «archivo»: PNG, JPEG o WebP de hasta 1 MB
 *   DELETE /api/admin/identidad/logo        → vuelve al logotipo institucional
 */

declare(strict_types=1);

const ID_LOGO_MAX_BYTES = 1048576;
const ID_LOGO_LADO_MAX = 4000;
/** Tipos admitidos (SVG no: puede llevar código y se abriría en el origen del geoportal). */
const ID_TIPOS = ['image/png' => 'png', 'image/jpeg' => 'jpg', 'image/webp' => 'webp'];
const ID_ALT_DEFECTO = 'Gobernación de Nariño';

function id_ajustes(): array
{
    $g = json_decode((string) gp_opcion('identidad', '{}'), true);
    $g = is_array($g) ? $g : [];
    return [
        'mostrar_logo' => (bool) ($g['mostrar_logo'] ?? true),
        'mostrar_pie' => (bool) ($g['mostrar_pie'] ?? true),
        'logo_alt' => is_string($g['logo_alt'] ?? null) && trim($g['logo_alt']) !== '' ? $g['logo_alt'] : ID_ALT_DEFECTO,
        'logo_archivo' => is_string($g['logo_archivo'] ?? null) ? $g['logo_archivo'] : '',
        'logo_version' => is_string($g['logo_version'] ?? null) ? $g['logo_version'] : '',
    ];
}

function id_guardar(array $a): void
{
    gp_guardar_opcion('identidad', json_encode($a, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
}

/** Ruta del logotipo propio guardado, o null si no hay (o se perdió el archivo). */
function id_ruta_logo(array $a): ?string
{
    if (!preg_match('/^logo\.(png|jpg|webp)$/', $a['logo_archivo'])) {
        return null;
    }
    try {
        $ruta = gp_ruta_datos('identidad/' . $a['logo_archivo']);
    } catch (Throwable) {
        return null;
    }
    return is_file($ruta) ? $ruta : null;
}

/** Lo que necesitan la portada y el administrador (forma idéntica en la edición Python). */
function id_publica(?array $a = null): array
{
    $a ??= id_ajustes();
    $propio = id_ruta_logo($a) !== null;
    return [
        'mostrar_logo' => $a['mostrar_logo'],
        'mostrar_pie' => $a['mostrar_pie'],
        'logo_alt' => $a['logo_alt'],
        'logo_propio' => $propio,
        // null = el logotipo institucional que trae el sitio (assets/img/logo-gobernacion-narino.png)
        'logo_url' => $propio ? gp_url_publica() . '/api/identidad/logo?v=' . rawurlencode($a['logo_version']) : null,
    ];
}

/** Valida el archivo por su contenido (no por la extensión) y devuelve [tipo MIME, extensión]. */
function id_validar_logo(string $tmp, int $tam): array
{
    if ($tam <= 0) falla(422, 'El archivo del logotipo está vacío.');
    if ($tam > ID_LOGO_MAX_BYTES) falla(413, 'El logotipo supera 1 MB. Redúzcalo (p. ej. a 400 px de alto) e intente de nuevo.');
    $cabecera = (string) file_get_contents($tmp, false, null, 0, 16);
    $tipo = match (true) {
        str_starts_with($cabecera, "\x89PNG\r\n\x1a\n") => 'image/png',
        str_starts_with($cabecera, "\xFF\xD8\xFF") => 'image/jpeg',
        str_starts_with($cabecera, 'RIFF') && substr($cabecera, 8, 4) === 'WEBP' => 'image/webp',
        default => falla(422, 'Formato no admitido: use PNG, JPEG o WebP (SVG no se admite).'),
    };
    $info = @getimagesize($tmp);
    if ($info === false || ($info['mime'] ?? '') !== $tipo) falla(422, 'El archivo no es una imagen válida.');
    if ($info[0] < 16 || $info[1] < 16 || $info[0] > ID_LOGO_LADO_MAX || $info[1] > ID_LOGO_LADO_MAX) {
        falla(422, 'El logotipo debe medir entre 16 y ' . ID_LOGO_LADO_MAX . ' px por lado.');
    }
    return [$tipo, ID_TIPOS[$tipo]];
}

function id_validar_ajustes(array $d, array $a): array
{
    foreach (['mostrar_logo', 'mostrar_pie'] as $k) {
        if (!array_key_exists($k, $d)) continue;
        if (!is_bool($d[$k])) falla(422, "$k: debe ser verdadero o falso.");
        $a[$k] = $d[$k];
    }
    if (array_key_exists('logo_alt', $d)) {
        if (!is_string($d['logo_alt'])) falla(422, 'logo_alt: debe ser un texto.');
        $alt = trim(preg_replace('/\s+/', ' ', $d['logo_alt']));
        if ($alt === '' || mb_strlen($alt) > 120) falla(422, 'logo_alt: entre 1 y 120 caracteres (describe el logotipo para lectores de pantalla).');
        $a['logo_alt'] = $alt;
    }
    return $a;
}

function rutas_identidad(string $metodo, string $ruta): void
{
    if ($ruta === 'identidad/logo') {
        if ($metodo !== 'GET' && $metodo !== 'HEAD') falla(405, 'Método no permitido.');
        $a = id_ajustes();
        $logo = id_ruta_logo($a);
        if ($logo === null) falla(404, 'No hay un logotipo propio: se usa el institucional.');
        header('X-Content-Type-Options: nosniff');
        // La URL lleva la versión (?v=): cada logotipo nuevo tiene otra dirección
        enviar_archivo($logo, array_search(pathinfo($logo, PATHINFO_EXTENSION), ID_TIPOS, true) ?: 'application/octet-stream', null, 'public, max-age=86400');
    }
    if ($ruta !== 'admin/identidad' && $ruta !== 'admin/identidad/logo') {
        return;
    }
    $yo = usuario_actual();
    exigir_admin($yo);
    $a = id_ajustes();
    if ($ruta === 'admin/identidad') {
        if ($metodo === 'PUT') {
            $d = cuerpo_json();
            $a = id_validar_ajustes($d, $a);
            id_guardar($a);
            bitacora($yo['username'], 'identidad', 'sitio', implode(', ', array_keys($d)));
        } elseif ($metodo !== 'GET') {
            falla(405, 'Método no permitido.');
        }
        json_respuesta(id_publica($a));
    }
    if ($metodo === 'POST') {
        $f = archivo_recibido('archivo');
        [, $ext] = id_validar_logo($f['tmp_name'], (int) $f['size']);
        $dir = gp_ruta_datos('identidad');
        if (!is_dir($dir) && !@mkdir($dir, 0750, true)) falla(500, 'No se pudo crear la carpeta de la identidad en los datos del geoportal.');
        $anterior = id_ruta_logo($a);
        $destino = $dir . '/logo.' . $ext;
        if (!move_uploaded_file($f['tmp_name'], $destino)) falla(500, 'No se pudo guardar el logotipo.');
        if ($anterior !== null && $anterior !== $destino) @unlink($anterior);
        $a['logo_archivo'] = 'logo.' . $ext;
        $a['logo_version'] = substr(hash_file('sha256', $destino), 0, 12);
        id_guardar($a);
        bitacora($yo['username'], 'identidad_logo', 'sitio', 'logotipo propio ' . $a['logo_archivo']);
        json_respuesta(id_publica($a), 201);
    }
    if ($metodo === 'DELETE') {
        $anterior = id_ruta_logo($a);
        if ($anterior !== null) @unlink($anterior);
        $a['logo_archivo'] = '';
        $a['logo_version'] = '';
        id_guardar($a);
        bitacora($yo['username'], 'identidad_logo', 'sitio', 'logotipo institucional');
        json_respuesta(id_publica($a));
    }
    falla(405, 'Método no permitido.');
}
