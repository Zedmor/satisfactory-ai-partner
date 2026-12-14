import { ApplicationCommandOptionType, Client, Events, GatewayIntentBits, MessageFlags } from 'discord.js';
import { requestDesign, designStatus, designTargets } from './designer.mjs';
import { deliverReport, factoryPowerStatus, factoryReport, scheduleReports } from './reports.mjs';
import { ask, mentionText, recentJobs, scheduleJobs, runQueue, manageQueue, queueText, queueReports, clean } from './foreman.mjs';
import { queueVisual } from './job-visual.mjs';
import { watchSaves } from '../tools/viewer/watch-saves.mjs';
import { operator, controlError } from './foreman.mjs';
import { permitted } from './queue-control.mjs';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const guildId = process.env.DISCORD_GUILD_ID;
const channelId = process.env.DISCORD_CHANNEL_ID;
const { DISCORD_BOT_TOKEN: token, DISCORD_USER_ID: configuredOwner } = process.env;
let owner = configuredOwner;
if (![guildId,channelId].every(id => /^\d{17,20}$/.test(id)) || !token || (owner && !/^\d{17,20}$/.test(owner))) {
  throw new Error('Set DISCORD_GUILD_ID, DISCORD_CHANNEL_ID, DISCORD_BOT_TOKEN and optionally a numeric DISCORD_USER_ID in bridge/.env');
}

const client = new Client({ intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMessages], allowedMentions: {parse: [], repliedUser:false} });
let stopReports, stopJobs, stopConstruction;
const stopQueue=runQueue();
const stopViewer=watchSaves();
async function shutdown() {
  await stopViewer();
  await stopQueue();
  await stopReports?.();
  await stopJobs?.();
  await stopConstruction?.();
  await client.destroy();
}
process.once('SIGTERM', shutdown);
process.once('SIGINT', shutdown);
client.once(Events.ClientReady, async () => {
  const application = await client.application.fetch();
  if (!owner && application.owner && !('members' in application.owner)) owner = application.owner.id;
  if (!owner) throw new Error('Set DISCORD_USER_ID for a team-owned application.');
  const guild = await client.guilds.fetch(guildId);
  await guild.commands.create({name: 'factory-status', description: 'Read factory power consumption'});
  await guild.commands.create({
    name: 'blueprint-design',
    description: 'Request a blueprint design (defaults to 2 heavy modular frames per minute)',
    options: [
      {
        name: 'target', type: ApplicationCommandOptionType.String,
        description: 'Item to produce (defaults to Heavy Modular Frame)',
        choices: designTargets.map(target => ({name: target, value: target})),
      },
      {
        name: 'rate', type: ApplicationCommandOptionType.Number,
        description: 'Items per minute (defaults to 2)', min_value: 0.1, max_value: 120,
      },
    ],
  });
  await guild.commands.create({
    name: 'blueprint-status',
    description: 'Check a blueprint design request',
    options: [{
      name: 'id', type: ApplicationCommandOptionType.String,
      description: 'Design request UUID', required: true,
    }],
  });
  await guild.commands.create({name: 'factory-report', description: 'Read the latest live factory operations report'});
  await guild.commands.create({name:'ask',description:'Ask Foreman privately about factory operations and jobs',
    options:[{name:'question',type:ApplicationCommandOptionType.String,description:'Your question',required:true,maxLength:900}]});
  await guild.commands.create({name:'jobs',description:'Check warehouse operations and recent blueprint jobs'});
  const S=ApplicationCommandOptionType.String;
  await guild.commands.create({name:'queue',description:'Review construction, add field work or manage the local worker',
    options:[
      {name:'action',type:S,description:'Choose a queue operation',choices:[
        ['Show board','show'],['Add a field request','add'],['Set priority','priority'],
        ['Pause after the current step','pause'],['Resume worker','resume'],['Run one worker step','run'],
        ['Preview installed blueprint placement','build'],['Check HM-1 quantity','stock'],['Check sustained production per minute','rate']
      ].map(([name,value])=>({name,value}))},
      {name:'id',type:S,description:'Job ID for add or priority, using lowercase letters, digits and hyphens',maxLength:54},
      {name:'rank',type:ApplicationCommandOptionType.Integer,description:'Priority for add or priority, lowest number first',minValue:1,maxValue:999},
      {name:'title',type:S,description:'Field work title or exact item name for stock and rate',maxLength:140},
      {name:'quantity',type:ApplicationCommandOptionType.Number,description:'Target amount or production per minute',minValue:0.001,maxValue:10000000},
      {name:'blueprint',type:S,description:'Installed HUB blueprint name, without the extension',maxLength:84},
      ...['x','y','z','yaw'].map(name=>({name,type:ApplicationCommandOptionType.Number,description:name==='yaw'?'Rotation in degrees':'World '+name+' in metres'}))
    ]});
  stopReports = scheduleReports(guild, channelId);
  stopJobs = scheduleJobs(guild, channelId);
  stopConstruction=queueReports(guild,channelId);
  console.log('Factory, blueprint, Foreman chat and job reports ready.');
});
client.on(Events.MessageCreate, async m=>{
  const question=mentionText(m,client.user?.id,guildId,channelId,owner);
  if(question===null)return;
  const typing=()=>m.channel.sendTyping().catch(()=>{});
  const t=setInterval(typing,8000);typing();
  try{
    const ref=m.reference?.messageId?await m.fetchReference().catch(()=>null):null;
    const answer=await ask(question,'channel',ref?.author.id===client.user.id && ref.channelId===channelId ? ref.content : '');
    await m.reply({...(typeof answer==='string'?{content:answer}:answer),allowedMentions:{parse:[],repliedUser:false}});
  }catch{console.warn('Foreman could not deliver the mention reply.');}
  finally{clearInterval(t);}
});
client.on(Events.InteractionCreate, async interaction => {
  if(interaction.isButton() && interaction.customId.startsWith('work:')){
    if(!permitted(interaction,owner,guildId,channelId)||interaction.message.author.id!==client.user.id)
      return interaction.reply({content:'Only the configured operator can approve this.',flags:MessageFlags.Ephemeral});
    await interaction.deferUpdate();
    const scope=interaction.message.flags.has(MessageFlags.Ephemeral)?'private':'channel';
    const content=await operator.confirm(interaction.customId,scope).catch(()=>controlError);
    await interaction.editReply({content:clean(content),components:[]});
    return;
  }
  if (!interaction.isChatInputCommand() || !['ask','jobs','queue','factory-report', 'factory-status', 'blueprint-design', 'blueprint-status'].includes(interaction.commandName)) return;
  if (!permitted(interaction,owner,guildId,channelId)) {
    await interaction.reply({content: 'This command is restricted to the configured operator and channel.', flags: MessageFlags.Ephemeral});
    return;
  }
  await interaction.deferReply({flags: MessageFlags.Ephemeral});
  let response;
  switch (interaction.commandName) {
    case 'queue': {
      const opt=interaction.options, action=opt.getString('action')??'show';
      try{
        const id=opt.getString('id'),rank=opt.getInteger('rank'),title=opt.getString('title');
        if(action==='build'){
          const pose=['x','y','z','yaw'].map(k=>opt.getNumber(k));
          if(!id||!opt.getString('blueprint')||!pose.every(Number.isFinite)){
            response='Provide a new ID, installed HUB blueprint, x, y, z in metres and yaw in degrees.';
          }else response=await operator.preview([{action,id,name:opt.getString('blueprint'),pose}],'private',true);
          break;
        }
        if(['run','rate','stock','priority','add','pause','resume'].includes(action)){
          const item=['rate','stock'].includes(action);
          response=clean(await operator.apply([{action:action==='add'?'field':action,id,rank,
            title:item?'Check '+title:title,item:item?title:'',quantity:opt.getNumber('quantity')}]));
          break;
        }
        const board=await manageQueue('show');
        const art=await queueVisual(board).catch(()=>null);
        await interaction.editReply({content:clean(queueText(board)),files:art?[{attachment:art,name:'construction.jpg'}]:[]});
        return;
      }catch{
        response=controlError+' For stock or rate supply a title with the item name, rank and quantity.';
        break;
      }
    }
    case 'ask':
      response=await ask(interaction.options.getString('question',true));
      break;
    case 'jobs':
      response=await recentJobs();
      break;
    case 'factory-report':
      await deliverReport(await factoryReport(), interaction.appPermissions, payload => interaction.editReply(payload));
      return;
    case 'factory-status':
      await deliverReport(await factoryPowerStatus(), interaction.appPermissions, payload => interaction.editReply(payload));
      return;
    case 'blueprint-design': {
      const target = interaction.options.getString('target') ?? undefined;
      const rate = interaction.options.getNumber('rate') ?? undefined;
      response = await requestDesign('discord', {target, rate})
        .catch(error => error?.message || 'Could not request the blueprint design.');
      break;
    }
    case 'blueprint-status': {
      const id = interaction.options.getString('id', true).trim();
      response = uuid.test(id)
        ? await designStatus(id.toLowerCase()).catch(() => 'Blueprint status is unavailable.')
        : 'Enter the design request UUID.';
      break;
    }
  }
  await interaction.editReply(response);
});
await client.login(token);
