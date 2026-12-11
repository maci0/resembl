; ---- 10003313 ----
?_0247:
    xor al, al
    pop ebx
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
?_0248: sub esp, 520
    mov eax, dword [esp+20CH]
    mov ecx, dword [esp+210H]
    mov dword [?_5510], eax
    mov eax, dword [esp+218H]
    mov dword [?_5512], eax
    push esi
    mov esi, dword [esp+218H]
    push ?_0162
    shr eax, 4
    and al, 01H
    mov dword [?_5511], ecx
    mov dword [?_5788], esi
    mov byte [?_5513], al
    call near [imp_SetUnhandledExceptionFilter]
    push 0
    call ?_3076
    add esp, 4
    lea edx, [esp+10CH]
    mov dword [esp+4H], eax
    push 256
    push edx
    push esi
    call near [imp_GetWindowTextA]
    push 260
    push ?_5789
    push 0
    call near [imp_GetModuleFileNameA]
    push 92
    push ?_5789
    call ?_3073
    mov byte [eax], 0
    lea eax, [esp+0CH]
    push eax
    call ?_3071
    lea ecx, [esp+118H]
    push eax
    push ecx
    push ?_5104
    push ?_5787
    call ?_3039
    mov al, byte [?_5512]
    add esp, 28
    test al, 01H
    je ?_0252
    push edi
    mov edi, ?_5060
?_0249: push edi
    push ?_5789
    lea edx, [esp+14H]
    push ?_5064
    push edx
    call ?_3039
    lea eax, [esp+1CH]
    push ?_5063
    push eax
    call ?_3038
    mov esi, eax
    add esp, 24
    test esi, esi
    jz ?_0251
    push 2
    push 0
    push esi
    call ?_3063
    push esi
    call ?_3042
    add esp, 16
    cmp eax, 65536
    jle ?_0250
    push esi
    call ?_3029
    lea ecx, [esp+10H]
    push ?_5103
    push ecx
    call ?_3038
    mov esi, eax
    push esi
    push ?_5102
    call ?_3035
    add esp, 20
?_0250: push esi
    call ?_3029
    add esp, 4
?_0251: add edi, 32
    cmp edi, ?_5061
    jl ?_0249
    pop edi
?_0252: test byte [?_5512], 08H
    jz ?_0253
    call near [imp_AllocConsole]
    push -11
    call near [imp_GetStdHandle]
    mov dword [?_5790], eax
?_0253: mov esi, ?_5059
?_0254: mov edx, dword [esi]
    mov eax, dword [?_5512]
    push edx
    push eax
    push ?_5787
    call ?_0154
    add esi, 4
    add esp, 12
    cmp esi, ?_5060
    jl ?_0254
    pop esi
    add esp, 520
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
?_0255: push esi
    mov esi, ?_5059
?_0256: mov eax, dword [esi]
    mov ecx, dword [?_5512]
    push eax
    push ecx
    push ?_5105
    call ?_0154
    add esi, 4
    add esp, 12
    cmp esi, ?_5060
    jl ?_0256
    mov al, byte [?_5512]
    xor esi, esi
    test al, 08H
    jz ?_0257
    call near [imp_FreeConsole]
    mov dword [?_5790], esi
?_0257: mov dword [?_5510], esi
    mov dword [?_5788], esi
    mov dword [?_5512], esi
    pop esi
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
?_0258: mov eax, dword [?_5510]
    test eax, eax
    jnz ?_0260
    push 48
    push ?_5109
    push ?_5108
    push 0
    call near [imp_MessageBoxA]
?_0259: ret
