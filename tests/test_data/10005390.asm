; ---- 10005390 ----
?_0498:
    sub esp, 20
    mov ecx, dword [esp+28H]
    push ebx
    push ebp
    push esi
    mov ebx, dword [ecx+34H]
    mov esi, dword [ecx+30H]
    mov edx, dword [ecx+20H]
    push edi
    mov edi, dword [esp+3CH]
    cmp ebx, esi
    mov dword [esp+14H], ebx
    mov eax, dword [edi+4H]
    mov ebp, dword [edi]
    mov dword [esp+10H], eax
    mov eax, dword [ecx+1CH]
    jnc ?_0499
    sub esi, ebx
    dec esi
    mov dword [esp+18H], esi
    jmp ?_0500
?_0499: mov ecx, dword [ecx+2CH]
    sub ecx, ebx
    mov dword [esp+18H], ecx
?_0500: mov ecx, dword [esp+28H]
    mov ecx, dword [?_5137+ecx*4]
    mov dword [esp+1CH], ecx
    mov ecx, dword [esp+2CH]
    mov ecx, dword [?_5137+ecx*4]
    mov dword [esp+20H], ecx
?_0501: cmp eax, 20
    jnc ?_0503
?_0502: mov ecx, dword [esp+10H]
    dec ecx
    mov dword [esp+10H], ecx
    xor ecx, ecx
    mov cl, byte [ebp]
    mov esi, ecx
    mov ecx, eax
    shl esi, cl
    add eax, 8
    or edx, esi
    inc ebp
    cmp eax, 20
    jc ?_0502
?_0503: mov ecx, dword [esp+1CH]
    mov esi, dword [esp+30H]
    and ecx, edx
    xor ebx, ebx
    mov bl, byte [esi+ecx*8]
    lea esi, [esi+ecx*8]
    test ebx, ebx
    je ?_0515
    xor ecx, ecx
    mov cl, byte [esi+1H]
    shr edx, cl
    sub eax, ecx
    mov dword [esp+2CH], ecx
    test bl, 10H
    jnz ?_0505
?_0504: test bl, 40H
    jne ?_0520
    mov ecx, dword [?_5137+ebx*4]
    mov ebx, dword [esi+4H]
    and ecx, edx
    add ecx, ebx
    xor ebx, ebx
    mov bl, byte [esi+ecx*8]
    lea esi, [esi+ecx*8]
    test ebx, ebx
    je ?_0515
    xor ecx, ecx
    mov cl, byte [esi+1H]
    shr edx, cl
    sub eax, ecx
    mov dword [esp+2CH], ecx
    test bl, 10H
    jz ?_0504
?_0505: and ebx, 0FH
    sub eax, ebx
    mov ecx, dword [?_5137+ebx*4]
    and ecx, edx
    add ecx, dword [esi+4H]
    mov dword [esp+28H], ecx
    mov ecx, ebx
    shr edx, cl
    cmp eax, 15
    jnc ?_0507
?_0506: mov ecx, dword [esp+10H]
    dec ecx
    mov dword [esp+10H], ecx
    xor ecx, ecx
    mov cl, byte [ebp]
    mov esi, ecx
    mov ecx, eax
    shl esi, cl
    add eax, 8
    or edx, esi
    inc ebp
    cmp eax, 15
    jc ?_0506
?_0507: mov ecx, dword [esp+20H]
    mov esi, dword [esp+34H]
    and ecx, edx
    xor ebx, ebx
    mov bl, byte [esi+ecx*8]
    lea esi, [esi+ecx*8]
    xor ecx, ecx
    mov cl, byte [esi+1H]
    shr edx, cl
    sub eax, ecx
    mov dword [esp+2CH], ecx
    test bl, 10H
    jnz ?_0509
?_0508: test bl, 40H
    jne ?_0517
    mov ecx, dword [?_5137+ebx*4]
    mov ebx, dword [esi+4H]
    and ecx, edx
    add ecx, ebx
    xor ebx, ebx
    mov bl, byte [esi+ecx*8]
    lea esi, [esi+ecx*8]
    xor ecx, ecx
    mov cl, byte [esi+1H]
    shr edx, cl
    sub eax, ecx
    mov dword [esp+2CH], ecx
    test bl, 10H
    jz ?_0508
?_0509: and ebx, 0FH
    cmp eax, ebx
    jnc ?_0511
?_0510: mov edi, dword [esp+10H]
    xor ecx, ecx
    mov cl, byte [ebp]
    dec edi
    mov dword [esp+10H], edi
    mov edi, ecx
    mov ecx, eax
    add eax, 8
    shl edi, cl
    or edx, edi
    inc ebp
    cmp eax, ebx
    jc ?_0510
?_0511: mov edi, dword [?_5137+ebx*4]
    mov ecx, dword [esi+4H]
    mov esi, dword [esp+18H]
    and edi, edx
    add edi, ecx
    mov ecx, ebx
    shr edx, cl
    mov ecx, dword [esp+28H]
    sub eax, ebx
    sub esi, ecx
    mov ecx, dword [esp+38H]
    mov dword [esp+18H], esi
    mov esi, dword [ecx+28H]
    mov ecx, dword [esp+14H]
    mov ebx, ecx
    sub ebx, esi
    cmp ebx, edi
    jc ?_0512
    mov esi, ecx
    sub esi, edi
    mov edi, dword [esp+28H]
    inc ecx
    mov bl, byte [esi]
    inc esi
    mov byte [ecx-1H], bl
    inc ecx
    mov bl, byte [esi]
    inc esi
    mov byte [ecx-1H], bl
    sub edi, 2
    mov dword [esp+28H], edi
    jmp ?_0514
?_0512: sub esi, ecx
    mov ebx, dword [esp+28H]
    add esi, edi
    mov edi, esi
    mov esi, dword [esp+38H]
    mov esi, dword [esi+2CH]
    sub esi, edi
    cmp ebx, edi
    jbe ?_0514
    sub ebx, edi
    mov dword [esp+28H], ebx
?_0513: mov bl, byte [esi]
    mov byte [ecx], bl
    inc ecx
    inc esi
    dec edi
    jnz ?_0513
    mov esi, dword [esp+38H]
    mov esi, dword [esi+28H]
?_0514: mov bl, byte [esi]
    mov edi, dword [esp+28H]
    mov byte [ecx], bl
    inc ecx
    inc esi
    dec edi
    mov dword [esp+28H], edi
    jnz ?_0514
    mov edi, dword [esp+3CH]
    mov dword [esp+14H], ecx
    jmp ?_0516
?_0515: xor ecx, ecx
    mov cl, byte [esi+1H]
    shr edx, cl
    sub eax, ecx
    mov cl, byte [esi+4H]
    mov esi, dword [esp+14H]
    mov byte [esi], cl
    mov ecx, dword [esp+18H]
    inc esi
    dec ecx
    mov dword [esp+14H], esi
    mov dword [esp+18H], ecx
?_0516: mov ecx, dword [esp+18H]
    mov ebx, dword [esp+10H]
    cmp ecx, 258
    jc ?_0518
    cmp ebx, 10
    jc ?_0518
    jmp ?_0501
?_0517: mov ecx, dword [edi+4H]
    mov ebx, dword [esp+10H]
    mov esi, eax
    sub ecx, ebx
    shr esi, 3
    cmp esi, ecx
    mov dword [edi+18H], ?_5119
    jnc ?_0524
    jmp ?_0523
?_0518: mov ecx, dword [edi+4H]
    mov esi, eax
    sub ecx, ebx
    shr esi, 3
    cmp esi, ecx
    jnc ?_0519
    mov ecx, esi
?_0519: mov esi, dword [esp+38H]
    sub ebp, ecx
    mov dword [esi+20H], edx
    lea edx, [ecx*8]
    sub eax, edx
    add ecx, ebx
    mov dword [esi+1CH], eax
    mov edx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, edx
    add ecx, eax
    mov dword [edi], ebp
    mov dword [edi+8H], ecx
    mov ecx, dword [esp+14H]
    mov dword [esi+34H], ecx
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 20
    ret
?_0520: test bl, 20H
    jz ?_0522
    mov ecx, dword [edi+4H]
    mov ebx, dword [esp+10H]
    mov esi, eax
    sub ecx, ebx
    shr esi, 3
    cmp esi, ecx
    jnc ?_0521
    mov ecx, esi
?_0521: mov esi, dword [esp+38H]
    sub ebp, ecx
    mov dword [esi+20H], edx
    lea edx, [ecx*8]
    sub eax, edx
    add ecx, ebx
    mov dword [esi+1CH], eax
    mov edx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, edx
    add ecx, eax
    mov dword [edi], ebp
    mov dword [edi+8H], ecx
    mov ecx, dword [esp+14H]
    mov dword [esi+34H], ecx
    pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 20
    ret
?_0522: mov ecx, dword [edi+4H]
    mov ebx, dword [esp+10H]
    mov esi, eax
    sub ecx, ebx
    shr esi, 3
    cmp esi, ecx
    mov dword [edi+18H], ?_5120
    jnc ?_0524
?_0523: mov ecx, esi
?_0524: mov esi, dword [esp+38H]
    sub ebp, ecx
    mov dword [esi+20H], edx
    lea edx, [ecx*8]
    sub eax, edx
    add ecx, ebx
    mov dword [esi+1CH], eax
    mov edx, dword [edi]
    mov eax, ebp
    mov dword [edi+4H], ecx
    mov ecx, dword [edi+8H]
    sub eax, edx
    add ecx, eax
    mov dword [edi], ebp
    mov dword [edi+8H], ecx
    mov ecx, dword [esp+14H]
    mov dword [esi+34H], ecx
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    add esp, 20
    ret
    nop
