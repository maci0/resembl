; ---- 10003E40 ----
?_0346:
    sub esp, 48
    mov eax, dword [esp+38H]
    push ebx
    mov ebx, dword [esp+38H]
    push ebp
    mov ecx, dword [eax]
    mov edx, dword [eax+4H]
    mov eax, dword [ebx+20H]
    mov ebp, dword [ebx+1CH]
    mov dword [esp+8H], ecx
    mov ecx, dword [ebx+34H]
    mov dword [esp+10H], eax
    mov eax, dword [ebx+30H]
    push esi
    cmp ecx, eax
    push edi
    mov dword [esp+14H], edx
    mov dword [esp+44H], ecx
    jnc ?_0347
    sub eax, ecx
    dec eax
    jmp ?_0348
?_0347: mov eax, dword [ebx+2CH]
    sub eax, ecx
?_0348: mov dword [esp+1CH], eax
?_0349: mov eax, dword [ebx]
    cmp eax, 9
    ja ?_0427
    jmp near [?_0428+eax*4]
?_0350: mov esi, dword [esp+18H]
    cmp ebp, 3
    jnc ?_0352
    mov eax, dword [esp+14H]
    mov edi, dword [esp+10H]
?_0351: test eax, eax
    je ?_0401
    xor ecx, ecx
    dec eax
    mov cl, byte [edi]
    mov dword [esp+4CH], 0
    mov edx, ecx
    mov ecx, ebp
    shl edx, cl
    add ebp, 8
    mov dword [esp+14H], eax
    or esi, edx
    inc edi
    cmp ebp, 3
    mov dword [esp+18H], esi
    mov dword [esp+10H], edi
    jc ?_0351
    jmp ?_0353
?_0352: mov edi, dword [esp+10H]
?_0353: mov eax, esi
    and eax, 07H
    mov ecx, eax
    shr eax, 1
    and ecx, 01H
    cmp eax, 3
    mov dword [ebx+18H], ecx
    ja ?_0349
    jmp near [?_0429+eax*4]
?_0354: sub ebp, 3
    mov dword [ebx], 1
    mov ecx, ebp
    and ecx, 07H
    shr esi, 3
    shr esi, cl
    sub ebp, ecx
    mov dword [esp+18H], esi
    jmp ?_0349
?_0355: mov edx, dword [esp+48H]
    lea eax, [esp+24H]
    push edx
    lea ecx, [esp+2CH]
    push eax
    lea edx, [esp+34H]
    push ecx
    lea eax, [esp+3CH]
    push edx
    push eax
    call ?_0629
    mov ecx, dword [esp+5CH]
    mov edx, dword [esp+38H]
    mov eax, dword [esp+3CH]
    push ecx
    mov ecx, dword [esp+44H]
    push edx
    mov edx, dword [esp+4CH]
    push eax
    push ecx
    push edx
    call ?_0431
    add esp, 40
    mov dword [ebx+4H], eax
    test eax, eax
    je ?_0402
    shr esi, 3
    mov dword [esp+18H], esi
    sub ebp, 3
    mov dword [ebx], 6
    jmp ?_0349
?_0356: shr esi, 3
    mov dword [esp+18H], esi
    sub ebp, 3
    mov dword [ebx], 3
    jmp ?_0349
?_0357: mov esi, dword [esp+18H]
    mov edi, dword [esp+14H]
    mov eax, dword [esp+10H]
    cmp ebp, 32
    jnc ?_0359
?_0358: xor edx, edx
    cmp edi, edx
    je ?_0404
    xor ecx, ecx
    mov dword [esp+4CH], edx
    mov cl, byte [eax]
    dec edi
    mov edx, ecx
    mov ecx, ebp
    shl edx, cl
    add ebp, 8
    mov dword [esp+14H], edi
    or esi, edx
    inc eax
    cmp ebp, 32
    mov dword [esp+10H], eax
    jc ?_0358
?_0359: mov edx, esi
    mov ecx, esi
    not edx
    and ecx, 0FFFFH
    shr edx, 16
    xor edx, ecx
    jne ?_0405
    xor ebp, ebp
    mov eax, ecx
    cmp eax, ebp
    mov dword [ebx+4H], ecx
    mov dword [esp+18H], ebp
    je ?_0372
    mov eax, 2
    mov dword [ebx], eax
    jmp ?_0349
?_0360: mov edi, dword [esp+14H]
    test edi, edi
    je ?_0406
    mov ecx, dword [esp+1CH]
    test ecx, ecx
    jne ?_0369
    mov ecx, dword [ebx+2CH]
    mov edx, dword [esp+44H]
    cmp edx, ecx
    jnz ?_0363
    mov eax, dword [ebx+30H]
    mov esi, dword [ebx+28H]
    cmp eax, esi
    jz ?_0363
    mov edx, esi
    cmp edx, eax
    mov dword [esp+44H], edx
    jnc ?_0361
    sub eax, edx
    dec eax
    mov ecx, eax
    jmp ?_0362
?_0361: sub ecx, edx
?_0362: test ecx, ecx
    mov dword [esp+1CH], ecx
    jnz ?_0369
?_0363: mov eax, dword [esp+4CH]
    mov edi, dword [esp+48H]
    push eax
    push edi
    push ebx
    mov dword [ebx+34H], edx
    call ?_0630
    mov edx, dword [ebx+34H]
    mov esi, dword [ebx+30H]
    add esp, 12
    cmp edx, esi
    mov dword [esp+4CH], eax
    mov dword [esp+44H], edx
    jnc ?_0364
    mov ecx, esi
    sub ecx, edx
    dec ecx
    jmp ?_0365
?_0364: mov ecx, dword [ebx+2CH]
    sub ecx, edx
?_0365: mov eax, dword [ebx+2CH]
    mov dword [esp+1CH], ecx
    cmp edx, eax
    mov dword [esp+20H], eax
    jnz ?_0368
    mov eax, dword [ebx+28H]
    cmp esi, eax
    jz ?_0368
    mov edx, eax
    cmp edx, esi
    mov dword [esp+44H], edx
    jnc ?_0366
    sub esi, edx
    dec esi
    mov ecx, esi
    jmp ?_0367
?_0366: mov ecx, dword [esp+20H]
    sub ecx, edx
?_0367: mov dword [esp+1CH], ecx
?_0368: test ecx, ecx
    je ?_0407
    mov edi, dword [esp+14H]
?_0369: mov eax, dword [ebx+4H]
    mov dword [esp+4CH], 0
    cmp eax, edi
    jbe ?_0370
    mov eax, edi
?_0370: cmp eax, ecx
    jbe ?_0371
    mov eax, ecx
?_0371: mov esi, dword [esp+10H]
    mov edi, dword [esp+44H]
    mov ecx, eax
    mov edx, ecx
    shr ecx, 2
    rep movsd
    mov ecx, edx
    mov edx, dword [esp+1CH]
    and ecx, 03H
    sub edx, eax
    rep movsb
    mov ecx, dword [esp+10H]
    mov edi, dword [esp+14H]
    mov esi, dword [esp+44H]
    add ecx, eax
    mov dword [esp+10H], ecx
    mov ecx, dword [ebx+4H]
    sub edi, eax
    add esi, eax
    sub ecx, eax
    mov dword [esp+14H], edi
    mov dword [esp+44H], esi
    mov dword [esp+1CH], edx
    mov dword [ebx+4H], ecx
    jne ?_0349
?_0372: mov eax, dword [ebx+18H]
    neg eax
    sbb eax, eax
    and eax, 07H
    mov dword [ebx], eax
    jmp ?_0349
?_0373: mov edi, dword [esp+18H]
    cmp ebp, 14
    jnc ?_0375
    mov esi, dword [esp+14H]
    mov eax, dword [esp+10H]
?_0374: test esi, esi
    je ?_0408
    xor ecx, ecx
    dec esi
    mov cl, byte [eax]
    mov dword [esp+4CH], 0
    mov edx, ecx
    mov ecx, ebp
    shl edx, cl
    add ebp, 8
    mov dword [esp+14H], esi
    or edi, edx
    inc eax
    cmp ebp, 14
    mov dword [esp+10H], eax
    jc ?_0374
?_0375: mov eax, edi
    and eax, 3FFFH
    mov ecx, eax
    mov dword [ebx+4H], eax
    and ecx, 1FH
    cmp ecx, 29
    ja ?_0410
    mov edx, eax
    and edx, 3E0H
    cmp edx, 928
    ja ?_0410
    mov esi, dword [esp+48H]
    push 4
    shr eax, 5
    and eax, 1FH
    lea eax, [eax+ecx+102H]
    mov ecx, dword [esi+28H]
    push eax
    push ecx
    call near [esi+20H]
    add esp, 12
    mov dword [ebx+0CH], eax
    test eax, eax
    je ?_0409
    shr edi, 14
    sub ebp, 14
    mov dword [ebx+8H], 0
    mov dword [ebx], 4
    jmp ?_0377
?_0376: mov edi, dword [esp+18H]
    mov esi, dword [esp+48H]
?_0377: mov edx, dword [ebx+4H]
    mov eax, dword [ebx+8H]
    shr edx, 10
    add edx, 4
    cmp eax, edx
    jnc ?_0381
?_0378: cmp ebp, 3
    jnc ?_0380
    mov eax, dword [esp+10H]
?_0379: mov ecx, dword [esp+14H]
    test ecx, ecx
    je ?_0411
    mov edx, ecx
    xor ecx, ecx
    mov cl, byte [eax]
    dec edx
    mov dword [esp+14H], edx
    mov edx, ecx
    mov ecx, ebp
    add ebp, 8
    shl edx, cl
    mov dword [esp+4CH], 0
    or edi, edx
    inc eax
    cmp ebp, 3
    mov dword [esp+10H], eax
    jc ?_0379
?_0380: mov ecx, dword [ebx+8H]
    mov eax, edi
    and eax, 07H
    sub ebp, 3
    mov edx, dword [?_4888+ecx*4]
    mov ecx, dword [ebx+0CH]
    shr edi, 3
    mov dword [ecx+edx*4], eax
    mov edx, dword [ebx+8H]
    inc edx
    mov dword [ebx+8H], edx
    mov eax, edx
    mov edx, dword [ebx+4H]
    shr edx, 10
    add edx, 4
    cmp eax, edx
    jc ?_0378
?_0381: mov ecx, dword [ebx+8H]
    mov eax, 19
    cmp ecx, eax
    jnc ?_0383
?_0382: mov ecx, dword [ebx+8H]
    mov edx, dword [?_4888+ecx*4]
    mov ecx, dword [ebx+0CH]
    mov dword [ecx+edx*4], 0
    mov edx, dword [ebx+8H]
    inc edx
    mov ecx, edx
    mov dword [ebx+8H], edx
    cmp ecx, eax
    jc ?_0382
?_0383: mov edx, dword [ebx+24H]
    push esi
    lea ecx, [ebx+14H]
    lea eax, [ebx+10H]
    push edx
    mov edx, dword [ebx+0CH]
    push ecx
    push eax
    push edx
    mov dword [eax], 7
    call ?_0570
    add esp, 20
    mov dword [esp+18H], eax
    test eax, eax
    jne ?_0412
    mov dword [ebx+8H], eax
    mov dword [ebx], 5
    jmp ?_0385
?_0384: mov edi, dword [esp+18H]
    mov esi, dword [esp+48H]
?_0385: mov eax, dword [ebx+4H]
    mov ecx, dword [ebx+8H]
    mov edx, eax
    and eax, 1FH
    shr edx, 5
    and edx, 1FH
    lea eax, [edx+eax+102H]
    cmp ecx, eax
    jnc ?_0396
?_0386: mov eax, dword [ebx+10H]
    cmp ebp, eax
    jnc ?_0388
?_0387: mov ecx, dword [esp+14H]
    test ecx, ecx
    je ?_0413
    mov edx, ecx
    xor ecx, ecx
    dec edx
    mov dword [esp+4CH], 0
    mov dword [esp+14H], edx
    mov edx, dword [esp+10H]
    mov cl, byte [edx]
    mov edx, ecx
    mov ecx, ebp
    shl edx, cl
    mov ecx, dword [esp+10H]
    add ebp, 8
    or edi, edx
    inc ecx
    cmp ebp, eax
    mov dword [esp+10H], ecx
    jc ?_0387
?_0388: mov eax, dword [?_5137+eax*4]
    mov ecx, dword [ebx+14H]
    and eax, edi
    xor edx, edx
    mov dl, byte [ecx+eax*8+1H]
    lea eax, [ecx+eax*8]
    mov dword [esp+18H], edx
    mov eax, dword [eax+4H]
    cmp eax, 16
    mov dword [esp+34H], eax
    jnc ?_0389
    mov ecx, edx
    sub ebp, edx
    mov edx, dword [ebx+0CH]
    shr edi, cl
    mov ecx, dword [ebx+8H]
    mov dword [edx+ecx*4], eax
    mov eax, dword [ebx+8H]
    inc eax
    jmp ?_0395
?_0389: cmp eax, 18
    mov ecx, 7
    jz ?_0390
    lea ecx, [eax-0EH]
?_0390: sub eax, 18
    mov dword [esp+1CH], ecx
    neg eax
    sbb eax, eax
    add ecx, edx
    and al, 0FFFFFFF8H
    mov dword [esp+20H], ecx
    add eax, 11
    cmp ebp, ecx
    jnc ?_0392
?_0391: mov ecx, dword [esp+14H]
    test ecx, ecx
    je ?_0413
    mov edx, ecx
    xor ecx, ecx
    dec edx
    mov dword [esp+4CH], 0
    mov dword [esp+14H], edx
    mov edx, dword [esp+10H]
    mov cl, byte [edx]
    mov edx, ecx
    mov ecx, ebp
    shl edx, cl
    mov ecx, dword [esp+10H]
    add ebp, 8
    or edi, edx
    inc ecx
    mov dword [esp+10H], ecx
    mov ecx, dword [esp+20H]
    cmp ebp, ecx
    jc ?_0391
    mov edx, dword [esp+18H]
?_0392: mov ecx, edx
    shr edi, cl
    mov ecx, dword [esp+1CH]
    mov ecx, dword [?_5137+ecx*4]
    and ecx, edi
    add eax, ecx
    mov ecx, dword [esp+1CH]
    shr edi, cl
    add ecx, edx
    mov dword [esp+18H], eax
    sub ebp, ecx
    mov ecx, dword [ebx+8H]
    mov dword [esp+1CH], ecx
    mov ecx, dword [ebx+4H]
    mov edx, ecx
    and ecx, 1FH
    shr edx, 5
    and edx, 1FH
    lea ecx, [edx+ecx+102H]
    mov edx, dword [esp+1CH]
    add eax, edx
    cmp eax, ecx
    ja ?_0414
    cmp dword [esp+34H], 16
    jnz ?_0393
    mov eax, edx
    cmp eax, 1
    jc ?_0414
    mov ecx, dword [ebx+0CH]
    mov ecx, dword [ecx+eax*4-4H]
    jmp ?_0394
?_0393: mov eax, dword [esp+1CH]
    xor ecx, ecx
?_0394: mov edx, dword [ebx+0CH]
    inc eax
    mov dword [edx+eax*4-4H], ecx
    mov edx, dword [esp+18H]
    dec edx
    mov dword [esp+18H], edx
    jnz ?_0394
?_0395: mov dword [ebx+8H], eax
    mov eax, dword [ebx+4H]
    mov ecx, dword [ebx+8H]
    mov edx, eax
    shr edx, 5
    and edx, 1FH
    and eax, 1FH
    lea eax, [edx+eax+102H]
    cmp ecx, eax
    jc ?_0386
?_0396: mov ecx, dword [ebx+24H]
    mov eax, dword [ebx+4H]
    push esi
    push ecx
    lea edx, [esp+40H]
    lea ecx, [esp+44H]
    push edx
    push ecx
    lea edx, [esp+2CH]
    lea ecx, [esp+30H]
    push edx
    mov edx, dword [ebx+0CH]
    push ecx
    mov ecx, eax
    shr ecx, 5
    and ecx, 1FH
    and eax, 1FH
    inc ecx
    push edx
    add eax, 257
    push ecx
    push eax
    mov dword [ebx+14H], 0
    mov dword [esp+44H], 9
    mov dword [esp+40H], 6
    call ?_0617
    mov edx, dword [ebx+0CH]
    mov dword [esp+3CH], eax
    mov eax, dword [esi+28H]
    push edx
    push eax
    call near [esi+24H]
    mov eax, dword [esp+44H]
    add esp, 44
    test eax, eax
    jne ?_0415
    mov ecx, dword [esp+38H]
    mov edx, dword [esp+3CH]
    mov eax, dword [esp+1CH]
    push esi
    push ecx
    mov ecx, dword [esp+28H]
    push edx
    push eax
    push ecx
    call ?_0431
    add esp, 20
    test eax, eax
    je ?_0418
    mov dword [ebx+4H], eax
    mov dword [ebx], 6
    jmp ?_0398
?_0397: mov edi, dword [esp+18H]
    mov esi, dword [esp+48H]
?_0398: mov eax, dword [esp+10H]
    mov edx, dword [esp+14H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov ecx, eax
    mov dword [esi+4H], edx
    mov edx, dword [esi+8H]
    sub ecx, edi
    mov dword [esi], eax
    mov eax, dword [esp+4CH]
    add edx, ecx
    mov dword [esi+8H], edx
    mov edx, dword [esp+44H]
    push eax
    push esi
    push ebx
    mov dword [ebx+34H], edx
    call ?_0433
    add esp, 12
    cmp eax, 1
    jne ?_0422
    mov ecx, dword [ebx+4H]
    push esi
    push ecx
    mov dword [esp+54H], 0
    call ?_0497
    mov eax, dword [ebx+20H]
    mov ecx, dword [ebx+34H]
    mov edi, dword [esi]
    mov edx, dword [esi+4H]
    mov ebp, dword [ebx+1CH]
    mov dword [esp+20H], eax
    mov eax, dword [ebx+30H]
    add esp, 8
    cmp ecx, eax
    mov dword [esp+10H], edi
    mov dword [esp+14H], edx
    mov dword [esp+44H], ecx
    jnc ?_0399
    sub eax, ecx
    dec eax
    jmp ?_0400
?_0399: mov eax, dword [ebx+2CH]
    sub eax, ecx
?_0400: mov dword [esp+1CH], eax
    mov eax, dword [ebx+18H]
    test eax, eax
    jne ?_0419
    mov dword [ebx], 0
    jmp ?_0349
?_0401: mov eax, dword [esp+48H]
    mov dword [ebx+20H], esi
    mov dword [ebx+1CH], ebp
    mov ecx, edi
    mov edx, dword [eax]
    mov ebp, dword [eax+8H]
    sub ecx, edx
    mov edx, dword [esp+44H]
    add ebp, ecx
    mov ecx, dword [esp+4CH]
    push ecx
    push eax
    mov dword [eax+4H], 0
    mov dword [eax+8H], ebp
    mov dword [eax], edi
    push ebx
    mov dword [ebx+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0402: mov eax, dword [esp+48H]
    mov edx, dword [esp+14H]
    mov dword [ebx+20H], esi
    mov dword [ebx+1CH], ebp
    mov ebp, dword [eax+8H]
    mov dword [eax+4H], edx
    mov edx, dword [eax]
    mov ecx, edi
    sub ecx, edx
    mov edx, dword [esp+44H]
    add ebp, ecx
    push -4
    push eax
    mov dword [eax+8H], ebp
    mov dword [eax], edi
    push ebx
    mov dword [ebx+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0403: mov eax, dword [esp+48H]
    mov ecx, dword [esp+14H]
    mov dword [ebx], 9
    add ebp, -3
    shr esi, 3
    mov dword [eax+18H], ?_5118
    mov dword [ebx+20H], esi
    mov dword [ebx+1CH], ebp
    mov ebp, dword [eax+8H]
    mov dword [eax+4H], ecx
    mov ecx, dword [eax]
    mov edx, edi
    push -3
    sub edx, ecx
    mov ecx, dword [esp+48H]
    add ebp, edx
    push eax
    mov dword [eax+8H], ebp
    mov dword [eax], edi
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0404: mov ecx, dword [esp+48H]
    mov dword [ebx+20H], esi
    mov dword [ebx+1CH], ebp
    mov esi, dword [ecx]
    mov ebp, dword [ecx+8H]
    mov dword [ecx+4H], edx
    mov edx, eax
    sub edx, esi
    mov dword [ecx], eax
    mov eax, dword [esp+44H]
    add ebp, edx
    mov edx, dword [esp+4CH]
    mov dword [ecx+8H], ebp
    push edx
    push ecx
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0405: mov ecx, dword [esp+48H]
    mov dword [ebx], 9
    mov edx, eax
    push -3
    mov dword [ecx+18H], ?_5117
    mov dword [ebx+20H], esi
    mov dword [ebx+1CH], ebp
    mov esi, dword [ecx]
    mov ebp, dword [ecx+8H]
    sub edx, esi
    add ebp, edx
    mov dword [ecx], eax
    mov eax, dword [esp+48H]
    push ecx
    mov dword [ecx+4H], edi
    mov dword [ecx+8H], ebp
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0406: mov ecx, dword [esp+18H]
    mov eax, dword [esp+48H]
    mov dword [ebx+20H], ecx
    mov ecx, dword [esp+10H]
    mov dword [ebx+1CH], ebp
    mov esi, dword [eax]
    mov ebp, dword [eax+8H]
    mov edx, ecx
    sub edx, esi
    mov dword [eax], ecx
    mov ecx, dword [esp+44H]
    add ebp, edx
    mov edx, dword [esp+4CH]
    mov dword [eax+4H], 0
    push edx
    push eax
    mov dword [eax+8H], ebp
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0407: mov eax, dword [esp+18H]
    mov ecx, dword [esp+14H]
    mov dword [ebx+20H], eax
    mov eax, dword [esp+10H]
    mov dword [ebx+1CH], ebp
    mov ebp, dword [edi]
    mov esi, dword [edi+8H]
    mov dword [edi+4H], ecx
    mov ecx, eax
    mov dword [edi], eax
    sub ecx, ebp
    add esi, ecx
    mov dword [edi+8H], esi
    mov dword [ebx+34H], edx
    mov edx, dword [esp+4CH]
    push edx
    push edi
    push ebx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0408: mov eax, dword [esp+48H]
    mov ecx, dword [esp+10H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov esi, dword [eax]
    mov ebp, dword [eax+8H]
    mov edx, ecx
    mov dword [eax], ecx
    mov ecx, dword [esp+44H]
    sub edx, esi
    add ebp, edx
    mov edx, dword [esp+4CH]
    push edx
    push eax
    mov dword [eax+4H], 0
    mov dword [eax+8H], ebp
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0409: mov eax, dword [esp+14H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov edx, dword [esi+8H]
    mov dword [esi+4H], eax
    mov eax, dword [esp+10H]
    push -4
    mov ecx, eax
    push esi
    sub ecx, edi
    mov dword [esi], eax
    add edx, ecx
    push ebx
    mov dword [esi+8H], edx
    mov edx, dword [esp+50H]
    mov dword [ebx+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0410: mov eax, dword [esp+48H]
    mov ecx, dword [esp+14H]
    mov dword [ebx], 9
    push -3
    mov dword [eax+18H], ?_5116
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov esi, dword [eax]
    mov ebp, dword [eax+8H]
    mov dword [eax+4H], ecx
    mov ecx, dword [esp+14H]
    push eax
    mov edx, ecx
    mov dword [eax], ecx
    mov ecx, dword [esp+4CH]
    sub edx, esi
    add ebp, edx
    push ebx
    mov dword [eax+8H], ebp
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0411: mov eax, dword [esp+10H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov ecx, dword [esi+8H]
    mov edx, eax
    sub edx, edi
    mov dword [esi], eax
    mov eax, dword [esp+44H]
    add ecx, edx
    mov dword [esi+8H], ecx
    mov ecx, dword [esp+4CH]
    push ecx
    push esi
    mov dword [esi+4H], 0
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0412: mov edx, dword [ebx+0CH]
    mov eax, dword [esi+28H]
    push edx
    push eax
    call near [esi+24H]
    mov eax, dword [esp+20H]
    add esp, 8
    cmp eax, -3
    jmp ?_0416
?_0413: mov eax, dword [esp+10H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov ecx, dword [esi+8H]
    mov edx, eax
    sub edx, edi
    mov dword [esi], eax
    mov eax, dword [esp+44H]
    add ecx, edx
    mov dword [esi+8H], ecx
    mov ecx, dword [esp+4CH]
    push ecx
    push esi
    mov dword [esi+4H], 0
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0414: mov edx, dword [ebx+0CH]
    mov eax, dword [esi+28H]
    push edx
    push eax
    call near [esi+24H]
    mov eax, dword [esp+18H]
    mov ecx, dword [esp+1CH]
    mov dword [ebx], 9
    mov dword [esi+18H], ?_5115
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov edx, eax
    mov dword [esi+4H], ecx
    mov ecx, dword [esi+8H]
    sub edx, edi
    mov dword [esi], eax
    mov eax, dword [esp+4CH]
    add ecx, edx
    push -3
    push esi
    mov dword [esi+8H], ecx
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 20
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0415: cmp dword [esp+18H], -3
?_0416: jnz ?_0417
    mov dword [ebx], 9
?_0417: mov eax, dword [esp+10H]
    mov ecx, dword [esp+14H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov edx, eax
    mov dword [esi+4H], ecx
    mov ecx, dword [esi+8H]
    sub edx, edi
    mov dword [esi], eax
    mov eax, dword [esp+44H]
    add ecx, edx
    mov dword [esi+8H], ecx
    mov ecx, dword [esp+18H]
    push ecx
    push esi
    push ebx
    mov dword [ebx+34H], eax
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0418: mov eax, dword [esp+10H]
    mov edx, dword [esp+14H]
    mov dword [ebx+20H], edi
    mov dword [ebx+1CH], ebp
    mov edi, dword [esi]
    mov ecx, eax
    mov dword [esi+4H], edx
    mov edx, dword [esi+8H]
    sub ecx, edi
    push -4
    add edx, ecx
    push esi
    mov dword [esi+8H], edx
    mov edx, dword [esp+4CH]
    mov dword [esi], eax
    push ebx
    mov dword [ebx+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0419: mov dword [ebx], 7
    jmp ?_0421
?_0420: mov ecx, dword [esp+44H]
    mov edi, dword [esp+10H]
    mov esi, dword [esp+48H]
?_0421: mov eax, dword [esp+4CH]
    mov dword [ebx+34H], ecx
    push eax
    push esi
    push ebx
    call ?_0630
    mov ecx, dword [ebx+34H]
    mov edx, dword [ebx+30H]
    add esp, 12
    cmp edx, ecx
    jz ?_0423
    mov edx, dword [esp+18H]
    mov dword [ebx+1CH], ebp
    mov dword [ebx+20H], edx
    mov edx, dword [esp+14H]
    mov ebp, dword [esi]
    mov dword [esi+4H], edx
    mov edx, edi
    mov dword [esi], edi
    sub edx, ebp
    mov ebp, dword [esi+8H]
    add ebp, edx
    mov dword [esi+8H], ebp
    mov dword [ebx+34H], ecx
?_0422: push eax
    push esi
    push ebx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0423: mov dword [ebx], 8
    jmp ?_0425
?_0424: mov ecx, dword [esp+44H]
    mov edi, dword [esp+10H]
    mov esi, dword [esp+48H]
?_0425: mov eax, dword [esp+18H]
    mov edx, dword [esp+14H]
    mov dword [ebx+20H], eax
    mov dword [ebx+1CH], ebp
    mov ebp, dword [esi]
    mov eax, edi
    mov dword [esi+4H], edx
    mov edx, dword [esi+8H]
    sub eax, ebp
    push 1
    add edx, eax
    push esi
    mov dword [esi+8H], edx
    mov dword [esi], edi
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
?_0426: mov ecx, dword [esp+18H]
    mov eax, dword [esp+48H]
    mov edx, dword [esp+14H]
    mov dword [ebx+20H], ecx
    mov ecx, dword [esp+10H]
    mov dword [ebx+1CH], ebp
    mov esi, dword [eax]
    mov ebp, dword [eax+8H]
    mov dword [eax+4H], edx
    mov edx, ecx
    sub edx, esi
    mov dword [eax], ecx
    mov ecx, dword [esp+44H]
    add ebp, edx
    push -3
    push eax
    mov dword [eax+8H], ebp
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
