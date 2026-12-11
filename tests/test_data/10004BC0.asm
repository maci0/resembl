; ---- 10004BC0 ----
?_0433:
    sub esp, 16
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+20H]
    push edi
    mov edi, dword [esp+28H]
    mov edx, dword [esi+20H]
    mov eax, dword [esi+4H]
    mov ecx, dword [edi+4H]
    mov ebp, dword [edi]
    mov ebx, dword [esi+1CH]
    mov dword [esp+28H], ecx
    mov ecx, dword [esi+30H]
    mov dword [esp+24H], edx
    mov edx, dword [esi+34H]
    mov dword [esp+10H], eax
    cmp edx, ecx
    jnc ?_0434
    sub ecx, edx
    dec ecx
    jmp ?_0435
?_0434: mov ecx, dword [esi+2CH]
    sub ecx, edx
?_0435: mov dword [esp+14H], ecx
?_0436: mov ecx, dword [eax]
    cmp ecx, 9
    ja ?_0495
    jmp near [?_0496+ecx*4]
?_0437: cmp dword [esp+14H], 258
    jc ?_0440
    cmp dword [esp+28H], 10
    jc ?_0440
    mov eax, dword [esp+24H]
    mov ecx, dword [esp+28H]
    mov dword [esi+20H], eax
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, ebx
    mov dword [edi], ebp
    add ecx, eax
    mov eax, dword [esp+10H]
    mov dword [edi+8H], ecx
    mov dword [esi+34H], edx
    mov ecx, dword [eax+18H]
    mov edx, dword [eax+14H]
    push edi
    push esi
    push ecx
    push edx
    xor ecx, ecx
    xor edx, edx
    mov cl, byte [eax+11H]
    mov dl, byte [eax+10H]
    push ecx
    push edx
    call ?_0498
    mov ecx, dword [edi+4H]
    mov edx, dword [esi+20H]
    mov ebp, dword [edi]
    mov ebx, dword [esi+1CH]
    mov dword [esp+40H], ecx
    mov ecx, dword [esi+30H]
    mov dword [esp+3CH], edx
    mov edx, dword [esi+34H]
    add esp, 24
    cmp edx, ecx
    mov dword [esp+2CH], eax
    jnc ?_0438
    sub ecx, edx
    dec ecx
    jmp ?_0439
?_0438: mov ecx, dword [esi+2CH]
    sub ecx, edx
?_0439: test eax, eax
    mov dword [esp+14H], ecx
    jz ?_0440
    mov ecx, dword [esp+10H]
    dec eax
    neg eax
    sbb eax, eax
    and eax, 02H
    add eax, 7
    mov dword [ecx], eax
    mov eax, ecx
    jmp ?_0436
?_0440: mov eax, dword [esp+10H]
    xor ecx, ecx
    mov cl, byte [eax+10H]
    mov dword [eax], 1
    mov dword [eax+0CH], ecx
    mov ecx, dword [eax+14H]
    mov dword [eax+8H], ecx
?_0441: mov eax, dword [eax+0CH]
    cmp ebx, eax
    mov dword [esp+18H], eax
    jnc ?_0443
?_0442: mov eax, dword [esp+28H]
    test eax, eax
    je ?_0486
    dec eax
    mov ecx, ebx
    mov dword [esp+28H], eax
    xor eax, eax
    mov al, byte [ebp]
    add ebx, 8
    shl eax, cl
    mov ecx, dword [esp+24H]
    mov dword [esp+2CH], 0
    or ecx, eax
    mov eax, dword [esp+18H]
    inc ebp
    cmp ebx, eax
    mov dword [esp+24H], ecx
    jc ?_0442
?_0443: mov ecx, dword [?_5137+eax*4]
    mov eax, dword [esp+24H]
    and ecx, eax
    mov eax, dword [esp+10H]
    mov eax, dword [eax+8H]
    lea eax, [eax+ecx*8]
    xor ecx, ecx
    mov dword [esp+18H], eax
    mov cl, byte [eax+1H]
    mov eax, dword [esp+24H]
    shr eax, cl
    mov dword [esp+1CH], ecx
    mov dword [esp+24H], eax
    mov eax, ecx
    sub ebx, eax
    mov eax, dword [esp+18H]
    xor ecx, ecx
    mov cl, byte [eax]
    test ecx, ecx
    jnz ?_0444
    mov ecx, dword [eax+4H]
    mov eax, dword [esp+10H]
    mov dword [eax+8H], ecx
    mov dword [eax], 6
    jmp ?_0436
?_0444: test cl, 10H
    jz ?_0445
    mov eax, dword [esp+10H]
    and ecx, 0FH
    mov dword [eax+8H], ecx
    mov ecx, dword [esp+18H]
    mov ecx, dword [ecx+4H]
    mov dword [eax], 2
    mov dword [eax+4H], ecx
    jmp ?_0436
?_0445: test cl, 40H
    jnz ?_0447
?_0446: mov eax, dword [esp+10H]
    mov dword [eax+0CH], ecx
    mov eax, dword [esp+18H]
    mov ecx, dword [eax+4H]
    lea ecx, [eax+ecx*8]
    mov eax, dword [esp+10H]
    mov dword [eax+8H], ecx
    jmp ?_0436
?_0447: mov eax, dword [esp+10H]
    test cl, 20H
    je ?_0485
    mov dword [eax], 7
    jmp ?_0436
?_0448: mov eax, dword [eax+8H]
    cmp ebx, eax
    mov dword [esp+18H], eax
    jnc ?_0450
?_0449: mov eax, dword [esp+28H]
    test eax, eax
    je ?_0486
    dec eax
    mov ecx, ebx
    mov dword [esp+28H], eax
    xor eax, eax
    mov al, byte [ebp]
    add ebx, 8
    shl eax, cl
    mov ecx, dword [esp+24H]
    mov dword [esp+2CH], 0
    or ecx, eax
    mov eax, dword [esp+18H]
    inc ebp
    cmp ebx, eax
    mov dword [esp+24H], ecx
    jc ?_0449
?_0450: mov ecx, dword [?_5137+eax*4]
    mov eax, dword [esp+24H]
    and ecx, eax
    mov eax, dword [esp+10H]
    add dword [eax+4H], ecx
    mov ecx, dword [esp+18H]
    mov eax, dword [esp+24H]
    shr eax, cl
    mov dword [esp+24H], eax
    mov eax, ecx
    sub ebx, eax
    mov eax, dword [esp+10H]
    xor ecx, ecx
    mov cl, byte [eax+11H]
    mov dword [eax], 3
    mov dword [eax+0CH], ecx
    mov ecx, dword [eax+18H]
    mov dword [eax+8H], ecx
?_0451: mov eax, dword [eax+0CH]
    cmp ebx, eax
    mov dword [esp+18H], eax
    jnc ?_0453
?_0452: mov eax, dword [esp+28H]
    test eax, eax
    je ?_0486
    dec eax
    mov ecx, ebx
    mov dword [esp+28H], eax
    xor eax, eax
    mov al, byte [ebp]
    add ebx, 8
    shl eax, cl
    mov ecx, dword [esp+24H]
    mov dword [esp+2CH], 0
    or ecx, eax
    mov eax, dword [esp+18H]
    inc ebp
    cmp ebx, eax
    mov dword [esp+24H], ecx
    jc ?_0452
?_0453: mov ecx, dword [?_5137+eax*4]
    mov eax, dword [esp+24H]
    and ecx, eax
    mov eax, dword [esp+10H]
    mov eax, dword [eax+8H]
    lea eax, [eax+ecx*8]
    xor ecx, ecx
    mov dword [esp+18H], eax
    mov cl, byte [eax+1H]
    mov eax, dword [esp+24H]
    shr eax, cl
    mov dword [esp+1CH], ecx
    sub ebx, ecx
    xor ecx, ecx
    mov dword [esp+24H], eax
    mov eax, dword [esp+18H]
    mov cl, byte [eax]
    test cl, 10H
    jz ?_0454
    mov eax, dword [esp+10H]
    and ecx, 0FH
    mov dword [eax+8H], ecx
    mov ecx, dword [esp+18H]
    mov ecx, dword [ecx+4H]
    mov dword [eax], 4
    mov dword [eax+0CH], ecx
    jmp ?_0436
?_0454: test cl, 40H
    jne ?_0487
    jmp ?_0446
?_0455: mov eax, dword [eax+8H]
    cmp ebx, eax
    mov dword [esp+18H], eax
    jnc ?_0457
?_0456: mov eax, dword [esp+28H]
    test eax, eax
    je ?_0486
    dec eax
    mov ecx, ebx
    mov dword [esp+28H], eax
    xor eax, eax
    mov al, byte [ebp]
    add ebx, 8
    shl eax, cl
    mov ecx, dword [esp+24H]
    mov dword [esp+2CH], 0
    or ecx, eax
    mov eax, dword [esp+18H]
    inc ebp
    cmp ebx, eax
    mov dword [esp+24H], ecx
    jc ?_0456
?_0457: mov ecx, dword [?_5137+eax*4]
    mov eax, dword [esp+24H]
    and ecx, eax
    mov eax, dword [esp+10H]
    add dword [eax+0CH], ecx
    mov ecx, dword [esp+18H]
    mov eax, dword [esp+24H]
    shr eax, cl
    mov dword [esp+24H], eax
    mov eax, ecx
    sub ebx, eax
    mov eax, dword [esp+10H]
    mov dword [eax], 5
?_0458: mov eax, dword [esi+28H]
    mov ecx, edx
    sub ecx, eax
    mov eax, dword [esp+10H]
    mov eax, dword [eax+0CH]
    cmp ecx, eax
    jnc ?_0459
    mov eax, dword [esi+2CH]
    mov ecx, dword [esi+28H]
    sub eax, ecx
    mov ecx, dword [esp+10H]
    sub eax, dword [ecx+0CH]
    add eax, edx
    mov dword [esp+1CH], eax
    jmp ?_0460
?_0459: mov ecx, edx
    sub ecx, eax
    mov dword [esp+1CH], ecx
?_0460: mov eax, dword [esp+10H]
    mov ecx, dword [eax+4H]
    test ecx, ecx
    je ?_0473
?_0461: mov ecx, dword [esp+14H]
    test ecx, ecx
    jne ?_0471
    mov eax, dword [esi+2CH]
    cmp edx, eax
    mov dword [esp+18H], eax
    jnz ?_0464
    mov eax, dword [esi+30H]
    mov ecx, dword [esi+28H]
    cmp eax, ecx
    jz ?_0464
    mov edx, ecx
    cmp edx, eax
    jnc ?_0462
    sub eax, edx
    dec eax
    jmp ?_0463
?_0462: mov eax, dword [esp+18H]
    sub eax, edx
?_0463: test eax, eax
    mov dword [esp+14H], eax
    jnz ?_0470
?_0464: mov dword [esi+34H], edx
    mov edx, dword [esp+2CH]
    push edx
    push edi
    push esi
    call ?_0630
    mov edx, dword [esi+34H]
    mov dword [esp+38H], eax
    mov eax, dword [esi+30H]
    add esp, 12
    cmp edx, eax
    jnc ?_0465
    mov ecx, eax
    sub ecx, edx
    dec ecx
    jmp ?_0466
?_0465: mov ecx, dword [esi+2CH]
    sub ecx, edx
?_0466: mov dword [esp+14H], ecx
    mov ecx, dword [esi+2CH]
    cmp edx, ecx
    mov dword [esp+18H], ecx
    jnz ?_0469
    mov ecx, dword [esi+28H]
    cmp eax, ecx
    jz ?_0469
    mov edx, ecx
    cmp edx, eax
    jnc ?_0467
    sub eax, edx
    dec eax
    jmp ?_0468
?_0467: mov eax, dword [esp+18H]
    sub eax, edx
?_0468: mov dword [esp+14H], eax
?_0469: mov eax, dword [esp+14H]
    test eax, eax
    je ?_0489
?_0470: mov eax, dword [esp+10H]
?_0471: mov ecx, dword [esp+1CH]
    inc edx
    mov dword [esp+2CH], 0
    mov cl, byte [ecx]
    mov byte [edx-1H], cl
    mov ecx, dword [esp+1CH]
    inc ecx
    mov dword [esp+1CH], ecx
    mov ecx, dword [esp+14H]
    dec ecx
    mov dword [esp+14H], ecx
    mov ecx, dword [esp+1CH]
    cmp ecx, dword [esi+2CH]
    jnz ?_0472
    mov ecx, dword [esi+28H]
    mov dword [esp+1CH], ecx
?_0472: mov ecx, dword [eax+4H]
    dec ecx
    mov dword [eax+4H], ecx
    jne ?_0461
?_0473: mov dword [eax], 0
    jmp ?_0436
?_0474: mov ecx, dword [esp+14H]
    test ecx, ecx
    jne ?_0484
    mov eax, dword [esi+2CH]
    cmp edx, eax
    mov dword [esp+18H], eax
    jnz ?_0477
    mov eax, dword [esi+30H]
    mov ecx, dword [esi+28H]
    cmp eax, ecx
    jz ?_0477
    mov edx, ecx
    cmp edx, eax
    jnc ?_0475
    sub eax, edx
    dec eax
    jmp ?_0476
?_0475: mov eax, dword [esp+18H]
    sub eax, edx
?_0476: test eax, eax
    mov dword [esp+14H], eax
    jnz ?_0483
?_0477: mov dword [esi+34H], edx
    mov edx, dword [esp+2CH]
    push edx
    push edi
    push esi
    call ?_0630
    mov edx, dword [esi+34H]
    mov dword [esp+38H], eax
    mov eax, dword [esi+30H]
    add esp, 12
    cmp edx, eax
    jnc ?_0478
    mov ecx, eax
    sub ecx, edx
    dec ecx
    jmp ?_0479
?_0478: mov ecx, dword [esi+2CH]
    sub ecx, edx
?_0479: mov dword [esp+14H], ecx
    mov ecx, dword [esi+2CH]
    cmp edx, ecx
    mov dword [esp+18H], ecx
    jnz ?_0482
    mov ecx, dword [esi+28H]
    cmp eax, ecx
    jz ?_0482
    mov edx, ecx
    cmp edx, eax
    jnc ?_0480
    sub eax, edx
    dec eax
    jmp ?_0481
?_0480: mov eax, dword [esp+18H]
    sub eax, edx
?_0481: mov dword [esp+14H], eax
?_0482: mov eax, dword [esp+14H]
    test eax, eax
    je ?_0489
?_0483: mov eax, dword [esp+10H]
?_0484: mov cl, byte [eax+8H]
    mov dword [esp+2CH], 0
    mov byte [edx], cl
    mov ecx, dword [esp+14H]
    inc edx
    dec ecx
    mov dword [esp+14H], ecx
    mov dword [eax], 0
    jmp ?_0436
?_0485: mov dword [eax], 9
    mov dword [edi+18H], ?_5120
    jmp ?_0488
?_0486: mov eax, dword [esp+24H]
    mov dword [esi+1CH], ebx
    mov dword [esi+20H], eax
    mov ebx, dword [edi]
    mov eax, dword [edi+8H]
    mov ecx, ebp
    sub ecx, ebx
    mov dword [edi+4H], 0
    add eax, ecx
    mov dword [edi], ebp
    mov dword [edi+8H], eax
    mov dword [esi+34H], edx
    mov edx, dword [esp+2CH]
    push edx
    push edi
    push esi
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_0487: mov eax, dword [esp+10H]
    mov dword [eax], 9
    mov dword [edi+18H], ?_5119
?_0488: mov ecx, dword [esp+24H]
    mov eax, dword [esp+28H]
    mov dword [esi+20H], ecx
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov ecx, ebp
    mov dword [edi+4H], eax
    mov eax, dword [edi+8H]
    sub ecx, ebx
    push -3
    add eax, ecx
    push edi
    mov dword [edi+8H], eax
    mov dword [edi], ebp
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_0489: mov eax, dword [esp+24H]
    mov ecx, dword [esp+28H]
    mov dword [esi+20H], eax
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, ebx
    mov dword [edi], ebp
    add ecx, eax
    mov dword [edi+8H], ecx
    mov ecx, dword [esp+2CH]
    push ecx
    push edi
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_0490: cmp ebx, 7
    jbe ?_0491
    mov ecx, dword [esp+28H]
    sub ebx, 8
    inc ecx
    dec ebp
    mov dword [esp+28H], ecx
?_0491: mov dword [esi+34H], edx
    mov edx, dword [esp+2CH]
    push edx
    push edi
    push esi
    call ?_0630
    mov edx, dword [esi+34H]
    mov ecx, dword [esi+30H]
    add esp, 12
    cmp ecx, edx
    jz ?_0492
    mov ecx, dword [esp+24H]
    mov dword [esi+1CH], ebx
    mov dword [esi+20H], ecx
    mov ecx, dword [esp+28H]
    mov ebx, dword [edi]
    mov dword [edi+4H], ecx
    mov ecx, ebp
    push eax
    sub ecx, ebx
    mov ebx, dword [edi+8H]
    add ebx, ecx
    push edi
    mov dword [edi+8H], ebx
    mov dword [edi], ebp
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_0492: mov eax, dword [esp+10H]
    mov dword [eax], 8
?_0493: mov ecx, dword [esp+24H]
    mov eax, dword [esp+28H]
    mov dword [esi+20H], ecx
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov ecx, ebp
    mov dword [edi+4H], eax
    mov eax, dword [edi+8H]
    sub ecx, ebx
    push 1
    add eax, ecx
    push edi
    mov dword [edi+8H], eax
    mov dword [edi], ebp
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_0494: mov eax, dword [esp+24H]
    mov ecx, dword [esp+28H]
    mov dword [esi+20H], eax
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, ebx
    push -3
    add ecx, eax
    push edi
    mov dword [edi+8H], ecx
    mov dword [edi], ebp
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
