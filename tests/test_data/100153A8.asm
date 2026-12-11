; ---- 100153A8 ----
?_2359:
    mov eax, dword [esp+34H]
    push 2
    push 0
    push 0
    and esi, 0FFFFH
    push 0
    push eax
    and ebp, 0FFFFH
    lea eax, [esi+esi*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    mov eax, ebp
    mov edx, dword [?_5634+ecx*4]
    lea eax, [eax+eax*2]
    push edx
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5634+eax*4]
    push ecx
    push 0
    call ?_2844
    add esp, 32
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 32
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
