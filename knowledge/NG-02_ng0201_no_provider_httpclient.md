---
id: NG-02
titulo: "NG0201: No provider found for _HttpClient (NullInjectorError)"
tecnologia: Angular
palabras_clave: "NG0201, NullInjectorError, No provider for HttpClient, No provider found, provideHttpClient, app.config.ts"
fuente_referencia: "Angular Official Documentation — Error NG0201 & HTTP Client Setup"
enlace_oficial: "https://angular.dev/errors/NG0201"
---

# NG-02 · NG0201: No provider found for _HttpClient (NullInjectorError)

## Descripción del problema
El sistema de inyección de dependencias de Angular no encuentra un proveedor registrado para la clase o token solicitado (muy frecuentemente `HttpClient` o un servicio propio sin `@Injectable({ providedIn: 'root' })`).

## Síntomas
- La aplicación falla al cargar un componente o servicio mostrando: `ERROR NullInjectorError: R3InjectorError(EnvironmentInjector)[MiServicio -> _HttpClient -> _HttpClient]: NullInjectorError: No provider for _HttpClient!` o `NG0201: No provider found`.

## Causas posibles
1. **Falta registrar `provideHttpClient()`** en la configuración global (`app.config.ts`) en aplicaciones Angular *standalone* (Angular 17+).
2. **En proyectos basados en módulos (`NgModule`),** falta importar `HttpClientModule` o configurar `provideHttpClient()` en `AppModule`.
3. **Un servicio personalizado carece del decorador `@Injectable({ providedIn: 'root' })`** y tampoco fue añadido al arreglo `providers`.

## Procedimiento de diagnóstico
1. Lee la cadena de inyección en el mensaje (`[Componente -> Servicio -> _HttpClient]`) para identificar exactamente qué clase carece de proveedor.
2. Revisa `src/app/app.config.ts` (o `app.module.ts` en proyectos con módulos) para comprobar si `provideHttpClient()` está declarado.
3. Si el error menciona un servicio propio, abre ese archivo `.service.ts` y verifica su decorador `@Injectable`.

## Soluciones
1. **Para `HttpClient` en Angular moderno (*standalone*), registra `provideHttpClient()` en `app.config.ts`:**
   ```typescript
   import { ApplicationConfig } from "@angular/core";
   import { provideHttpClient } from "@angular/common/http";

   export const appConfig: ApplicationConfig = {
     providers: [provideHttpClient()],
   };
   ```
2. **Para servicios propios, incluye `providedIn: 'root'`:**
   ```typescript
   @Injectable({ providedIn: "root" })
   export class UsuariosService {}
   ```

## Fuente de referencia
- **Referencia:** Angular Official Error Reference — *NG0201: No Provider Found*.
- **Enlace oficial:** https://angular.dev/errors/NG0201
