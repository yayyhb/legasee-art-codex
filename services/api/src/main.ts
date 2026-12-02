import 'reflect-metadata';
import { randomUUID } from 'node:crypto';
import { ArgumentsHost, Catch, Controller, Get, HttpException, Module, Post, Req, Res } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { Request, Response, NextFunction } from 'express';
import { config, obj, Problem } from './protocol.js';
import { identity } from './identity.js';
import { archive, createArchive, listArchives, me, newWorkspace, transaction, workspace } from './store.js';

function locale(request:Request) {
  return request.acceptsLanguages('de','en') || 'en';
}
@Catch()
class Errors {
  catch(error:unknown, host:ArgumentsHost) {
    const http=host.switchToHttp(), res=http.getResponse<Response>(), req=http.getRequest<Request>();
    const fallback=error instanceof HttpException ? error.getStatus() : 500;
    const issue=error instanceof Problem ? error :
      new Problem(fallback===404?'NOT_FOUND':fallback<500?'VALIDATION_ERROR':'INTERNAL_ERROR');
    const body=issue.response(locale(req),randomUUID());
    res.status(body.status).type('application/problem+json').send(body);
  }
}
@Controller('v1')
class PrivateApi {
  @Get('me')
  async me(@Req() req:Request) {
    return transaction(await identity(req.headers.authorization),null,me);
  }
  @Post('workspaces')
  async newWorkspace(@Req() req:Request,@Res({passthrough:true}) res:Response) {
    const principal=await identity(req.headers.authorization);
    const data=obj(req.body,['name']);
    const result=await transaction(principal,null,(db,actor)=>newWorkspace(db,actor,req.get('Idempotency-Key'),data.name));
    res.location('/v1/workspaces/'+result.id).set('ETag','"1"');
    return result;
  }
  @Get('workspaces/:w')
  async workspace(@Req() req:Request,@Res({passthrough:true}) res:Response) {
    const w=String(req.params.w);
    const result=await transaction(await identity(req.headers.authorization),w,db=>workspace(db,w));
    res.set('ETag','"'+result.version+'"'); return result;
  }
  @Post('workspaces/:w/archives')
  async create(@Req() req:Request,@Res({passthrough:true}) res:Response) {
    const w=String(req.params.w);
    const result=await transaction(await identity(req.headers.authorization),w,
      (db,actor)=>createArchive(db,actor,w,req.get('Idempotency-Key'),req.body));
    res.location('/v1/workspaces/'+w+'/archives/'+result.id).set('ETag','"1"');
    return result;
  }
  @Get('workspaces/:w/archives/:id')
  async archive(@Req() req:Request,@Res({passthrough:true}) res:Response) {
    const w=String(req.params.w);
    const result=await transaction(await identity(req.headers.authorization),w,db=>archive(db,w,String(req.params.id)));
    res.set('ETag','"'+result.version+'"'); return result;
  }
  @Get('workspaces/:w/archives')
  async list(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>listArchives(db,actor,w,req.query));
  }
}
@Module({controllers:[PrivateApi]}) class LocalModule {}
const app=await NestFactory.create(LocalModule,{logger:false});
app.getHttpAdapter().getInstance().disable('x-powered-by');
app.use((req:Request,res:Response,next:NextFunction)=>{
  res.set({'Cache-Control':'no-store','Content-Language':locale(req),'X-Content-Type-Options':'nosniff'});
  next();
});
app.useGlobalFilters(new Errors());
await app.listen(Number(config('LEGASEE_API_PORT')),'127.0.0.1');
