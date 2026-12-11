; ---- 10015690 ----
?_2378:
    mov ecx, dword [esp+10H]
    mov eax, dword [esp+4H]
    movzx dx, byte [esp+8H]
    and ecx, 0FFH
    mov word [eax+4H], dx
    mov dword [eax+0AH], ecx
    mov ecx, dword [esp+0CH]
    and ecx, 0FFH
    mov dword [eax+6H], ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2379: sub esp, 36
    push ebx
    push ebp
    push esi
    push edi
    push 1
    mov ecx, 25
    xor eax, eax
    mov edi, ?_5677
    push ?_5398
    xor ebp, ebp
    push 1112
    push ?_5397
    rep stosd
    mov dword [esp+20H], ebp
    mov dword [esp+24H], ebp
    call ?_0267
    push 1
    push ?_5396
    push 1133
    push ?_5397
    mov dword [?_5680], 47
    mov dword [?_5679], 50
    mov dword [?_5678], 41
    mov dword [?_5682], 33
    mov dword [?_5685], 30
    mov dword [?_5686], 31
    mov dword [?_5687], 32
    mov dword [?_5683], 23
    mov dword [?_5684], 53
    mov dword [?_5681], 20
    call ?_0267
    mov ebx, dword [?_5668]
    mov ecx, 732
    mov eax, 88
    mov edi, ?_5692
    add esp, 32
    mov dword [esp+20H], eax
    rep stosd
    mov dword [esp+1CH], ebp
    mov dword [esp+2CH], ebp
?_2380: lea edi, [ebx+ebp]
    xor eax, eax
    mov dword [esp+24H], edi
    mov al, byte [edi]
    mov esi, eax
    mov eax, dword [esp+20H]
    cmp esi, eax
    jz ?_2382
    xor ebx, ebx
    cmp ebp, 51832
    mov dword [esp+10H], ebx
    mov dword [esp+20H], esi
    mov dword [esp+14H], ebx
    jge ?_2383
    mov eax, dword [esp+1CH]
    mov ecx, edi
?_2381: xor edx, edx
    mov dl, byte [ecx]
    cmp edx, esi
    jnz ?_2383
    mov edx, dword [esp+14H]
    add ecx, 589
    inc edx
    inc eax
    cmp eax, 88
    mov dword [esp+14H], edx
    jl ?_2381
    jmp ?_2383
?_2382: mov eax, dword [esp+10H]
    inc eax
    xor ebx, ebx
    mov dword [esp+10H], eax
?_2383: push 1
    push ?_5395
    push 1168
    push ?_5397
    call ?_0267
    mov al, byte [edi+22H]
    add esp, 16
    mov dword [esp+28H], ebx
    mov ebx, dword [?_5668]
    test al, al
    jbe ?_2389
    lea eax, [edi+23H]
    mov dword [esp+18H], eax
?_2384: mov ecx, dword [esp+18H]
    mov ax, word [ecx]
    cmp ax, 65535
    jz ?_2388
    and eax, 7FFFH
    xor ecx, ecx
    mov esi, eax
    mov eax, dword [?_5693]
    mov edx, esi
    shl edx, 6
    add eax, edx
    mov cl, byte [esi+eax+21H]
    mov ecx, dword [?_5677+ecx*4]
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*2]
    lea eax, [ebx+ecx]
    lea edx, [eax+edx*4]
    xor eax, eax
    mov al, byte [edx]
    mov dword [esp+30H], eax
    xor eax, eax
    cmp ecx, 88
    jge ?_2386
    mov edi, ecx
    mov ebp, edx
?_2385: xor edx, edx
    mov dl, byte [ebp]
    cmp edx, dword [esp+30H]
    jnz ?_2386
    inc eax
    inc edi
    add ebp, 589
    cmp edi, 88
    jl ?_2385
?_2386: imul eax, dword [esp+10H]
    cdq
    idiv dword [esp+14H]
    add ecx, eax
    mov eax, dword [?_5692+esi*4]
    cmp ecx, eax
    jge ?_2387
    mov dword [?_5692+esi*4], ecx
?_2387: mov edi, dword [esp+24H]
?_2388: mov eax, dword [esp+28H]
    mov esi, dword [esp+18H]
    xor ecx, ecx
    inc eax
    mov cl, byte [edi+22H]
    add esi, 2
    cmp eax, ecx
    mov dword [esp+28H], eax
    mov dword [esp+18H], esi
    jl ?_2384
    mov ebp, dword [esp+2CH]
?_2389: mov edx, dword [esp+1CH]
    add ebp, 589
    inc edx
    cmp ebp, 51832
    mov dword [esp+1CH], edx
    mov dword [esp+2CH], ebp
    jl ?_2380
    push 1
    push ?_5394
    push 1198
    push ?_5397
    call ?_0267
    mov edx, dword [?_5693]
    add esp, 16
    mov eax, ?_5692
    pop edi
    pop esi
    pop ebp
    lea ecx, [edx+21H]
    pop ebx
?_2390: cmp dword [eax], 88
    jnz ?_2391
    xor edx, edx
    mov dl, byte [ecx]
    mov edx, dword [?_5677+edx*4]
    mov dword [eax], edx
?_2391: add eax, 4
    add ecx, 65
    cmp eax, ?_5693
    jl ?_2390
    add esp, 36
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
