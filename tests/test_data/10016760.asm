; ---- 10016760 ----
?_2524:
    sub esp, 1040
    mov eax, dword [?_5693]
    push ebx
    push ebp
    push esi
    xor ebx, ebx
    xor ebp, ebp
    xor esi, esi
    cmp eax, ebx
    push edi
    mov dword [esp+14H], ebx
    mov dword [esp+10H], ebx
    mov dword [esp+18H], ebx
    jz ?_2526
    mov eax, dword [esp+424H]
    cmp eax, -1
    jnz ?_2527
    push 1
    push ?_5422
    push 3250
?_2525: push ?_5397
    call ?_0267
    add esp, 16
?_2526: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 1040
    ret
