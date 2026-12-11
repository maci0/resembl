; ---- 10015B86 ----
?_2399:
    mov ecx, dword [?_5693]
    push ebp
    push esi
    push 732
    push 65
    push ecx
    call ?_3143
    push esi
    call ?_3029
    push 1
    push ?_5402
    push 1334
    push ?_5397
    call ?_0267
    call ?_2379
    push 1
    push ?_5401
    push 1338
    push ?_5397
    call ?_0267
    call ?_2765
    push 1
    push ?_5400
    push 1342
    push ?_5397
    call ?_0267
    add esp, 68
    xor esi, esi
?_2400: mov edx, dword [?_5668]
    mov ebp, dword [?_5693]
    mov dword [esp+10H], 0
    mov dword [esp+14H], 64
    lea edi, [esi+edx+23H]
?_2401: mov dx, word [edi]
    cmp dx, -1
    jz ?_2403
    mov eax, edx
    mov ebx, ebp
    and eax, 7FFFH
    mov ecx, eax
    shl ecx, 6
    add ebx, ecx
    mov ecx, eax
    add ecx, ebx
    mov cl, byte [ecx]
    cmp cl, 2
    jz ?_2402
    cmp cl, 6
    jnz ?_2403
?_2402: cmp eax, 253
    jz ?_2403
    test dh, 0FFFFFF80H
    jz ?_2403
    inc dword [esp+10H]
?_2403: mov eax, dword [esp+14H]
    add edi, 2
    dec eax
    mov dword [esp+14H], eax
    jnz ?_2401
    mov eax, dword [?_5668]
    mov dl, byte [esp+10H]
    mov bl, byte [esi+eax+21H]
    add esi, 589
    add bl, dl
    cmp esi, 51832
    mov byte [esi+eax-22CH], bl
    jl ?_2400
    call ?_3027
    push 1
    push ?_5399
    push 1416
    push ?_5397
    call ?_0267
    add esp, 16
    xor eax, eax
    pop ebp
    pop edi
    pop esi
    pop ebx
    add esp, 520
    ret
    nop
    nop
    nop
