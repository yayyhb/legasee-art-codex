import 'reflect-metadata';
import { createHash, randomUUID } from 'node:crypto';
import { ArgumentsHost, Catch, Controller, Delete, Get, HttpCode, HttpException, Module, Post, Put, Req, Res } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { Request, Response, NextFunction } from 'express';
import { config, obj, Problem } from './protocol.js';
import { identity } from './identity.js';
import { createMemory, searchMemories, timeline } from './memories.js';
import { exportTexts, readRecollection } from './memory-read.js';
import { archive, createArchive, listArchives, listQuestionPrompts, me, newWorkspace, transaction, workspace } from './store.js';
import { beginComplete, cancel, MAX_BYTES, persist, receive, reserve, uploadStatus } from './quarantine.js';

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
  @Get('question-prompts')
  questions(@Req() req:Request) {
    obj(req.query,[]);
    return listQuestionPrompts();
  }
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
  @Post('workspaces/:w/archives/:id/memories')
  async memory(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>
      createMemory(db,actor,w,String(req.params.id),req.get('Idempotency-Key'),req.body));
  }
  @Get('workspaces/:w/archives/:id/timeline')
  async timeline(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>timeline(db,actor,w,String(req.params.id),req.query));
  }
  @Post('workspaces/:w/archives/:id/search')
  @HttpCode(200)
  async search(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>
      searchMemories(db,actor,w,String(req.params.id),req.body));
  }
  @Get('workspaces/:w/archives/:id/memories/:mid/perspectives/:pid/body')
  async recollection(@Req() req:Request) {
    return readRecollection(req.headers.authorization,String(req.params.w),String(req.params.id),
      String(req.params.mid),String(req.params.pid));
  }
  @Get('workspaces/:w/archives/:id/exports/self-authored-text.zip')
  async textExport(@Req() req:Request,@Res() res:Response) {
    const zip=await exportTexts(req.headers.authorization,String(req.params.w),String(req.params.id),locale(req));
    res.set('Content-Digest','sha-256=:'+createHash('sha256').update(zip).digest('base64')+':');
    res.attachment('legasee-texts.zip').type('application/zip').send(zip);
  }
  @Post('workspaces/:w/archives/:id/uploads')
  async reserve(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>
      reserve(db,actor,w,String(req.params.id),req.get('Idempotency-Key'),req.body));
  }
  @Get('workspaces/:w/uploads/:id')
  async status(@Req() req:Request) {
    const w=String(req.params.w);
    return transaction(await identity(req.headers.authorization),w,db=>uploadStatus(db,w,String(req.params.id)));
  }
  @Put('workspaces/:w/uploads/:id/parts/1')
  async part(@Req() req:Request) {
    const w=String(req.params.w),id=String(req.params.id),user=await identity(req.headers.authorization);
    const session=await transaction(user,w,db=>uploadStatus(db,w,id));
    if (!['reserved','received'].includes(session.state)) throw new Problem('INVALID_TRANSITION');
    if (req.get('Content-Type')!=='application/octet-stream' || req.get('Content-Encoding')) throw new Problem('VALIDATION_ERROR');
    const length=Number(req.get('Content-Length'));
    if (length>MAX_BYTES) throw new Problem('UPLOAD_TOO_LARGE');
    if (length!==session.byteSize) throw new Problem('CHECKSUM_MISMATCH');
    const chunks:Buffer[]=[];
    let size=0;
    for await (const chunk of req) {
      size+=chunk.length;
      if (size>length) throw new Problem('CHECKSUM_MISMATCH');
      chunks.push(chunk);
    }
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>receive(db,actor,w,id,Buffer.concat(chunks,size)));
  }
  @Post('workspaces/:w/uploads/:id/complete')
  @HttpCode(200)
  async complete(@Req() req:Request) {
    const w=String(req.params.w),id=String(req.params.id),user=await identity(req.headers.authorization);
    await transaction(user,w,(db,actor)=>beginComplete(db,actor,w,id,req.body));
    return transaction(await identity(req.headers.authorization),w,(db,actor)=>persist(db,actor,w,id));
  }
  @Delete('workspaces/:w/uploads/:id')
  @HttpCode(204)
  async cancel(@Req() req:Request) {
    const w=String(req.params.w);
    await transaction(await identity(req.headers.authorization),w,(db,actor)=>cancel(db,actor,w,String(req.params.id)));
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
