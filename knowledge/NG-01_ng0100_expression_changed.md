---
id: NG-01
titulo: "NG0100: ExpressionChangedAfterItHasBeenCheckedError en Angular"
tecnologia: Angular
palabras_clave: "NG0100, ExpressionChangedAfterItHasBeenCheckedError, Expression has changed after it was checked, ngAfterViewInit, ChangeDetectorRef"
fuente_referencia: "Angular Official Documentation — Error NG0100"
enlace_oficial: "https://angular.dev/errors/NG0100"
---

# NG-01 · NG0100: ExpressionChangedAfterItHasBeenCheckedError

## Descripción del problema
En modo de desarrollo, Angular ejecuta una segunda pasada de verificación inmediatamente después de la detección de cambios para garantizar que los valores enlazados en la plantilla HTML no muten durante el mismo ciclo de renderizado. Si una expresión cambia entre ambas lecturas, lanza `NG0100`.

## Síntomas
- Consola del navegador muestra: `ERROR RuntimeError: NG0100: ExpressionChangedAfterItHasBeenCheckedError: Expression has changed after it was checked. Previous value: 'false'. Current value: 'true'`.

## Causas posibles
1. **Modificar propiedades enlazadas a la vista dentro de `ngAfterViewInit` o `ngAfterContentInit`:** para ese momento la plantilla padre ya fue evaluada.
2. **Getters o métodos en la plantilla HTML con efectos secundarios** o que devuelven referencias o valores distintos en cada lectura (`Math.random()`, `new Date()`).
3. **Componentes hijos que emiten eventos síncronos** durante su inicialización cambiando el estado del padre.

## Procedimiento de diagnóstico
1. Identifica en el mensaje el componente y los valores `Previous value` y `Current value`.
2. Busca en la plantilla `.html` qué expresión o enlace (`{{ ... }}` o `[propiedad]="..."`) muestra ese valor.
3. Revisa si esa propiedad se modifica dentro de `ngAfterViewInit`, o si proviene de un método llamado directamente en el HTML.

## Soluciones
1. **Mover la inicialización del estado a `ngOnInit`** siempre que no dependa de elementos del DOM (`@ViewChild`).
2. **Usar Angular Signals (`signal()` / `computed()`)** para derivar estado reactivo de forma predecible.
3. **Si el cambio en `ngAfterViewInit` es estrictamente necesario**, notificar explícitamente al detector de cambios:
   ```typescript
   constructor(private cdr: ChangeDetectorRef) {}

   ngAfterViewInit(): void {
     this.cargando = false;
     this.cdr.detectChanges();
   }
   ```

## Fuente de referencia
- **Referencia:** Angular Official Error Reference — *NG0100: ExpressionChangedAfterItHasBeenCheckedError*.
- **Enlace oficial:** https://angular.dev/errors/NG0100
